// applesr — Apple VideoToolbox super-resolution (VTSuperResolutionScaler: ML, 4x, temporal)
// as a raw-frame filter for the appleup pipeline.
//
//   stdin : rgb48le frames, W x H (gamma-encoded RGB, as decoded by appleup)
//   stdout: rgb48le frames, OW x OH
//
// The 4x model output is brought to OW x OH with an edge-renormalised, antialiased separable
// Lanczos-3 (pixel-centre aligned), then clamped to [0,1], x65535 and rounded.
// Frames listed in --cuts restart the temporal state (no carry-over across scene cuts).
// --discard N runs the first N frames through the model to prime its temporal state but does
// not output them (used when a resumed run starts mid-shot).
// --bypass skips the model (4x pixel replication instead): tests the resampler only.
//
// Build: scripts/build.sh   (macOS 26+, Apple silicon)
import CoreMedia
import CoreVideo
import Dispatch
import Foundation
import VideoToolbox

setvbuf(stderr, nil, _IOLBF, 0)
signal(SIGPIPE, SIG_IGN)

func log(_ s: String) { fputs(s + "\n", stderr) }
func fail(_ s: String) -> Never { log("applesr: " + s); exit(1) }

// ------------------------------------------------------------------ options --

var W = 0, H = 0, OW = 0, OH = 0, fpsNum = 60, fpsDen = 1, discard = 0
var cuts = Set<Int>()
var download = false, checkOnly = false, bypass = false
var args = CommandLine.arguments.dropFirst().makeIterator()
while let a = args.next() {
    func val() -> String { guard let v = args.next() else { fail("missing value for \(a)") }; return v }
    switch a {
    case "--size":
        let p = val().split(separator: "x").compactMap { Int($0) }; W = p[0]; H = p[1]
    case "--out":
        let p = val().split(separator: "x").compactMap { Int($0) }; OW = p[0]; OH = p[1]
    case "--fps":
        let p = val().split(separator: "/").compactMap { Int($0) }
        guard let n = p.first, n > 0 else { fail("bad --fps") }
        fpsNum = n; fpsDen = p.count > 1 && p[1] > 0 ? p[1] : 1
    case "--discard": discard = max(0, Int(val()) ?? 0)
    case "--bypass": bypass = true
    case "--cuts": cuts = Set(val().split(separator: ",").compactMap { Int($0) })
    case "--download-model": download = true
    case "--check": checkOnly = true
    default: fail("unknown argument \(a)")
    }
}
if W == 0 { W = 1920; H = 1080 }
if OW == 0 { OW = 2 * W; OH = 2 * H }
let HW = 4 * W, HH = 4 * H
if OW > HW || OH > HH { fail("output \(OW)x\(OH) is larger than the 4x model output \(HW)x\(HH)") }

// --------------------------------------------------------- model / session --

var cfg: VTSuperResolutionScalerConfiguration?
if !bypass {
guard VTSuperResolutionScalerConfiguration.isSupported else { fail("VTSuperResolutionScaler not supported") }
guard let c = VTSuperResolutionScalerConfiguration(
    frameWidth: W, frameHeight: H, scaleFactor: 4, inputType: .video, usePrecomputedFlow: false,
    qualityPrioritization: .normal, revision: VTSuperResolutionScalerConfiguration.defaultRevision)
else { fail("no configuration for \(W)x\(H) at 4x (video input is limited to 1920x1080)") }
cfg = c

if c.configurationModelStatus != .ready {
    guard download else { fail("Apple's SR model is not installed; re-run with --download-model") }
    log("Downloading Apple's super-resolution model...")
    let done = DispatchSemaphore(value: 0)
    c.downloadConfigurationModel { _ in done.signal() }
    while done.wait(timeout: .now() + 2) == .timedOut {
        log(String(format: "  %.0f%%", c.configurationModelPercentageAvailable * 100))
    }
    // The completion error is unreliable (reports failure after success); status is authoritative.
    guard c.configurationModelStatus == .ready else { fail("model download failed") }
}
}
log("applesr: " + (bypass ? "BYPASS (no model)" : "model ready, revision "
    + "\(VTSuperResolutionScalerConfiguration.defaultRevision.rawValue)")
    + "; \(W)x\(H) -> \(HW)x\(HH) -> \(OW)x\(OH); cuts \(cuts.sorted()); discard \(discard)")
if checkOnly { exit(0) }

let processor = VTFrameProcessor()
if let cfg { do { try processor.startSession(configuration: cfg) } catch { fail("startSession: \(error)") } }

func makePool(_ base: [String: Any], _ w: Int, _ h: Int) -> CVPixelBufferPool {
    var attrs = base
    attrs[kCVPixelBufferWidthKey as String] = w
    attrs[kCVPixelBufferHeightKey as String] = h
    if attrs[kCVPixelBufferPixelFormatTypeKey as String] == nil {
        attrs[kCVPixelBufferPixelFormatTypeKey as String] = kCVPixelFormatType_64RGBAHalf
    }
    if attrs[kCVPixelBufferIOSurfacePropertiesKey as String] == nil {
        attrs[kCVPixelBufferIOSurfacePropertiesKey as String] = [String: Any]()
    }
    var pool: CVPixelBufferPool?
    CVPixelBufferPoolCreate(nil, nil, attrs as CFDictionary, &pool)
    guard let pool else { fail("could not create a \(w)x\(h) buffer pool") }
    return pool
}
let noAttrs: [String: Any] = [:]
let srcPool = makePool(cfg.map { $0.sourcePixelBufferAttributes as [String: Any] } ?? noAttrs, W, H)
let dstPool = makePool(cfg.map { $0.destinationPixelBufferAttributes as [String: Any] } ?? noAttrs, HW, HH)

func newBuffer(_ pool: CVPixelBufferPool) -> CVPixelBuffer {
    var b: CVPixelBuffer?
    CVPixelBufferPoolCreatePixelBuffer(nil, pool, &b)
    guard let b, CVPixelBufferGetPixelFormatType(b) == kCVPixelFormatType_64RGBAHalf else {
        fail("unexpected pixel buffer format")
    }
    return b
}

// ------------------------------------------------------------- Lanczos-3 --

struct Kernel { var lo: [Int] = [], n: [Int] = [], off: [Int] = [], w: [Float] = [] }

func lanczos(_ inSize: Int, _ outSize: Int, a: Double = 3) -> Kernel {
    func sinc(_ x: Double) -> Double { x == 0 ? 1 : sin(.pi * x) / (.pi * x) }
    let scale = Double(inSize) / Double(outSize), ss = max(scale, 1), support = a * ss
    var k = Kernel()
    for i in 0..<outSize {
        let c = (Double(i) + 0.5) * scale
        let lo = max(Int(floor(c - support)), 0), hi = min(Int(ceil(c + support)), inSize)
        var ws = (lo..<hi).map { j -> Double in
            let x = (Double(j) + 0.5 - c) / ss
            return abs(x) < a ? sinc(x) * sinc(x / a) : 0
        }
        let sum = ws.reduce(0, +)
        ws = ws.map { $0 / sum }
        k.lo.append(lo); k.n.append(hi - lo); k.off.append(k.w.count)
        k.w += ws.map { Float($0) }
    }
    return k
}
let kx = lanczos(HW, OW), ky = lanczos(HH, OH)

// ------------------------------------------------------------------- I/O --

let inCount = W * H * 3, outCount = OW * OH * 3
let inBuf = UnsafeMutablePointer<UInt16>.allocate(capacity: inCount)
let outBuf = UnsafeMutablePointer<UInt16>.allocate(capacity: outCount)
let tmp = UnsafeMutablePointer<Float>.allocate(capacity: HH * OW * 3)

func readFull(_ p: UnsafeMutableRawPointer, _ n: Int) -> Bool {
    var got = 0
    while got < n {
        let r = read(0, p + got, n - got)
        if r < 0 && errno == EINTR { continue }
        if r <= 0 { if got == 0 { return false }; fail("truncated input frame (\(got)/\(n) bytes)") }
        got += r
    }
    return true
}

func writeFull(_ p: UnsafeRawPointer, _ n: Int) {
    var put = 0
    while put < n {
        let r = write(1, p + put, n - put)
        if r < 0 && errno == EINTR { continue }
        if r <= 0 { fail("output closed") }
        put += r
    }
}

func fillSource(_ b: CVPixelBuffer) {
    CVPixelBufferLockBaseAddress(b, [])
    defer { CVPixelBufferUnlockBaseAddress(b, []) }
    let base = CVPixelBufferGetBaseAddress(b)!.assumingMemoryBound(to: Float16.self)
    let stride = CVPixelBufferGetBytesPerRow(b) / 2
    let inv: Float = 1 / 65535
    DispatchQueue.concurrentPerform(iterations: H) { y in
        let s = inBuf + y * W * 3, d = base + y * stride
        for x in 0..<W {
            d[4 * x] = Float16(Float(s[3 * x]) * inv)
            d[4 * x + 1] = Float16(Float(s[3 * x + 1]) * inv)
            d[4 * x + 2] = Float16(Float(s[3 * x + 2]) * inv)
            d[4 * x + 3] = 1
        }
    }
}

func downscale(_ b: CVPixelBuffer) {
    CVPixelBufferLockBaseAddress(b, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(b, .readOnly) }
    let base = CVPixelBufferGetBaseAddress(b)!.assumingMemoryBound(to: Float16.self)
    let stride = CVPixelBufferGetBytesPerRow(b) / 2
    kx.w.withUnsafeBufferPointer { xw in
        DispatchQueue.concurrentPerform(iterations: HH) { y in
            let row = base + y * stride, t = tmp + y * OW * 3
            for i in 0..<OW {
                var r: Float = 0, g: Float = 0, bl: Float = 0
                let lo = kx.lo[i], off = kx.off[i]
                for k in 0..<kx.n[i] {
                    let w = xw[off + k], p = row + 4 * (lo + k)
                    r += w * Float(p[0]); g += w * Float(p[1]); bl += w * Float(p[2])
                }
                t[3 * i] = r; t[3 * i + 1] = g; t[3 * i + 2] = bl
            }
        }
    }
    let rowLen = OW * 3
    ky.w.withUnsafeBufferPointer { yw in
        DispatchQueue.concurrentPerform(iterations: OH) { y in
            let acc = UnsafeMutablePointer<Float>.allocate(capacity: rowLen)
            defer { acc.deallocate() }
            acc.initialize(repeating: 0, count: rowLen)
            let lo = ky.lo[y], off = ky.off[y]
            for k in 0..<ky.n[y] {
                let w = yw[off + k], src = tmp + (lo + k) * rowLen
                for x in 0..<rowLen { acc[x] += w * src[x] }
            }
            let o = outBuf + y * rowLen
            for x in 0..<rowLen { o[x] = UInt16(min(max(acc[x], 0), 1) * 65535 + 0.5) }
        }
    }
}

// Test hook: 4x pixel replication instead of the model.
func replicate(_ src: CVPixelBuffer, _ dst: CVPixelBuffer) {
    CVPixelBufferLockBaseAddress(src, .readOnly)
    CVPixelBufferLockBaseAddress(dst, [])
    defer { CVPixelBufferUnlockBaseAddress(src, .readOnly); CVPixelBufferUnlockBaseAddress(dst, []) }
    let s = CVPixelBufferGetBaseAddress(src)!.assumingMemoryBound(to: Float16.self)
    let d = CVPixelBufferGetBaseAddress(dst)!.assumingMemoryBound(to: Float16.self)
    let ss = CVPixelBufferGetBytesPerRow(src) / 2, ds = CVPixelBufferGetBytesPerRow(dst) / 2
    DispatchQueue.concurrentPerform(iterations: HH) { y in
        let sr = s + (y / 4) * ss, dr = d + y * ds
        for x in 0..<HW { for c in 0..<4 { dr[4 * x + c] = sr[4 * (x / 4) + c] } }
    }
}

// ------------------------------------------------------------------ loop --

var prevSrc: VTFrameProcessorFrame?, prevOut: VTFrameProcessorFrame?
var n = 0
var srSec = 0.0, totalSec = 0.0
let t0 = Date()
while readFull(inBuf, inCount * 2) {
    autoreleasepool {  // long runs: drain per frame (no run loop in a CLI)
        let tf = Date()
        if cuts.contains(n) { prevSrc = nil; prevOut = nil }
        let src = newBuffer(srcPool), dst = newBuffer(dstPool)
        fillSource(src)
        let ts = Date()
        if bypass {
            replicate(src, dst)
        } else {
            let pts = CMTime(value: CMTimeValue(n * fpsDen), timescale: CMTimeScale(fpsNum))
            guard let sf = VTFrameProcessorFrame(buffer: src, presentationTimeStamp: pts),
                  let df = VTFrameProcessorFrame(buffer: dst, presentationTimeStamp: pts),
                  let params = VTSuperResolutionScalerParameters(
                      sourceFrame: sf, previousFrame: prevSrc, previousOutputFrame: prevOut, opticalFlow: nil,
                      submissionMode: prevSrc == nil ? .random : .sequential, destinationFrame: df)
            else { fail("could not build parameters for frame \(n)") }
            let done = DispatchSemaphore(value: 0)
            var err: Error?
            processor.process(parameters: params) { _, e in err = e; done.signal() }
            done.wait()
            if let err { fail("frame \(n): \(err)") }
            prevSrc = sf; prevOut = df
        }
        srSec += Date().timeIntervalSince(ts)
        if n >= discard {
            downscale(dst)
            writeFull(outBuf, outCount * 2)
        }
        totalSec += Date().timeIntervalSince(tf)
        n += 1
        if n % 60 == 0 {
            log(String(format: "applesr: %d frames, SR %.3f s/frame, filter %.3f s/frame, wall %.2f fps",
                       n, srSec / Double(n), totalSec / Double(n), Double(n) / Date().timeIntervalSince(t0)))
        }
    }
}
if cfg != nil { processor.endSession() }
log(String(format: "applesr: done, %d frames (%d discarded); SR %.3f s/frame; filter %.3f s/frame; wall %.1f s",
           n, min(n, discard), srSec / Double(max(n, 1)), totalSec / Double(max(n, 1)),
           Date().timeIntervalSince(t0)))
