import AppKit
import SwiftUI
import JARVISKit

/// Exercise actual shared widget artwork without loading a WidgetKit extension,
/// contacting a service, or changing native accessibility settings.
@main struct NeuralCoreRenderChecks {
    @MainActor static func main() throws {
        let output = URL(fileURLWithPath: CommandLine.arguments[1])
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
        var assertions = 0
        func check(_ condition: Bool, _ message: String) {
            if !condition {
                fputs("FAIL: \(message)\n", stderr)
                exit(1)
            }
            assertions += 1
        }
        func pixels(_ image: CGImage) -> [UInt8] {
            var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
            bytes.withUnsafeMutableBytes { raw in
                let context = CGContext(data: raw.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width*4, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
                context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
            }
            return bytes
        }
        func difference(_ lhs: [UInt8], _ rhs: [UInt8]) -> Double {
            zip(lhs, rhs).reduce(0.0) { $0 + Double(abs(Int($1.0)-Int($1.1))) } / Double(lhs.count)
        }
        /// Whether two renders show the same picture. Repeated host renders of one
        /// unchanged view occasionally differ by a single level in a few hundred
        /// bytes (measured mean difference up to 0.001), so byte equality would be
        /// flaky. A genuine dependence moves this by two orders of magnitude more.
        func same(_ lhs: CGImage, _ rhs: CGImage) -> Bool {
            difference(pixels(lhs), pixels(rhs)) < 0.02
        }
        func save(_ image: CGImage, _ name: String) throws {
            try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name + ".png"))
        }
        @MainActor func render<V: View>(_ view: V, size: CGSize) -> CGImage {
            let renderer = ImageRenderer(content: view.frame(width: size.width, height: size.height).environment(\.colorScheme, .dark))
            renderer.scale = 2
            guard let image = renderer.cgImage else { preconditionFailure("Missing native render") }
            check(image.width == Int(size.width*2) && image.height == Int(size.height*2), "Changed widget footprint")
            return image
        }
        /// Mean red level over a band of columns.
        func mean(_ data: [UInt8], _ image: CGImage, from: Int, to: Int) -> Double {
            var sum = 0.0
            for y in 0..<image.height { for x in from..<to { sum += Double(data[(y*image.width+x)*4]) } }
            return sum / Double(image.height*(to-from))
        }
        func scene(_ layout: JARVISNeuralCoreLayout, _ phase: Double) -> some View {
            ZStack {
                Color.black
                JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: phase, layerSet: .phaseArtwork)
            }
        }

        let states = [JARVISNeuralCoreTelemetry(cached: nil, placeholder: true), JARVISNeuralCoreTelemetry(cached: nil)]
        for (name, layout, size) in [
            ("iphone", JARVISNeuralCoreLayout.phone, CGSize(width: 360, height: 170)),
            ("iphone-small", .phone, CGSize(width: 329, height: 155)),
            ("watch", .watch, CGSize(width: 172, height: 76)),
            ("watch-small", .watch, CGSize(width: 150, height: 64))
        ] {
            // The selector stack's three layers must compose to the complete artwork.
            for phase in [0.0, 0.19, 0.50, 0.81] {
                let complete = render(ZStack {
                    Color.black
                    JARVISNeuralCoreArtwork(telemetry: states[0], layout: layout, motionPhase: phase, allowsMotion: true)
                }, size: size)
                let split = render(ZStack(alignment: .topLeading) {
                    Color.black
                    JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: phase, layerSet: .staticBackground)
                    JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: phase, layerSet: .phaseArtwork)
                    JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: phase, layerSet: .staticForeground)
                    JARVISNeuralCoreWordmark(layout: layout)
                }, size: size)
                let delta = difference(pixels(complete), pixels(split))
                // Measured 0 when correct and 0.37 or more with the faintest layer
                // (the glass limb) missing, so 0.1 separates the two with room for noise.
                check(delta < 0.1, "Split/complete compositing mismatch \(name): \(delta)")
                if phase == 0.19 { try save(complete, name + "-connectome") }

                // Nothing drawn may depend on telemetry: it feeds accessibility only.
                let signalLost = render(ZStack {
                    Color.black
                    JARVISNeuralCoreArtwork(telemetry: states[1], layout: layout, motionPhase: phase, allowsMotion: true)
                }, size: size)
                check(same(complete, signalLost), "Artwork must not vary with telemetry or freshness: \(name)")
            }

            let frozenA = render(JARVISNeuralCoreArtwork(telemetry: states[0], layout: layout, motionPhase: 0, allowsMotion: false), size: size)
            let frozenB = render(JARVISNeuralCoreArtwork(telemetry: states[0], layout: layout, motionPhase: 0.81, allowsMotion: false), size: size)
            check(same(frozenA, frozenB), "Disabled motion must remain phase-independent")
            try save(frozenA, name + "-static")

            for layer in [JARVISNeuralCoreArtworkLayerSet.staticBackground, .staticForeground] {
                let a = render(JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: 0, layerSet: layer), size: size)
                let b = render(JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: 0.81, layerSet: layer), size: size)
                check(same(a, b), "Hoisted layers must not vary with phase")
            }

            // Motion: scenes differ, reach both outer sides, and close into a loop.
            let sceneA = render(scene(layout, 0), size: size)
            let sceneB = render(scene(layout, 0.25), size: size)
            let aBytes = pixels(sceneA), bBytes = pixels(sceneB)
            check(difference(aBytes, bBytes) > 0.5, "Scenes must actually change with selected phase")
            check(same(sceneA, render(scene(layout, 1), size: size)), "Motion must loop")
            for range in [0..<sceneA.width/3, sceneA.width*2/3..<sceneA.width] {
                var changes = 0
                for y in 0..<sceneA.height { for x in range {
                    let index = (y*sceneA.width+x)*4
                    if abs(Int(aBytes[index]) - Int(bBytes[index])) > 8 { changes += 1 }
                } }
                check(changes > 10, "Motion must reach each visible outer side")
            }
            // Arriving at the end of the loop must land on its beginning. The
            // heartbeat is a deliberate sharp attack, so the heart is excluded.
            let endBytes = pixels(render(scene(layout, 1 - 1e-6), size: size))
            let radius = min(size.height*0.325, size.width*0.22) * 2
            var wrapSum = 0.0, wrapCount = 0.0
            for y in 0..<sceneA.height { for x in 0..<sceneA.width {
                let dx = Double(x) - Double(sceneA.width)/2, dy = Double(y) - Double(sceneA.height)/2
                guard (dx*dx + dy*dy).squareRoot() > Double(radius) * 0.70 else { continue }
                let index = (y*sceneA.width+x)*4
                wrapSum += Double(abs(Int(aBytes[index]) - Int(endBytes[index])))
                wrapCount += 1
            } }
            print("\(name) loop wrap error outside heart=\(wrapSum/wrapCount)")
            check(wrapSum/wrapCount < 0.05, "The loop must close without a jump: \(wrapSum/wrapCount)")
            try save(sceneA, name + "-scene-phase-a")
            try save(sceneB, name + "-scene-phase-b")

            // Any frame the system freezes on must be a finished picture.
            let levels = (0..<8).map { index -> Double in
                let image = render(ZStack {
                    Color.black
                    JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: Double(index)/8, layerSet: .complete)
                }, size: size)
                return mean(pixels(image), image, from: 0, to: image.width)
            }
            let swing = (levels.max()! - levels.min()!) / levels.max()!
            print("\(name) brightness swing across loop=\(swing)")
            check(swing < 0.15, "Brightness must stay level across the loop: \(swing)")

            // The Watch complication is drawn over the face: no opaque fill.
            let clear = pixels(render(JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: 0.19, layerSet: .complete), size: size))
            check(clear[3] == 0 && clear[clear.count - 1] == 0, "Artwork must leave its corners transparent")

            let visibleCore = render(ZStack {
                Color.black
                JARVISNeuralCoreFrameArtwork(layout: layout, motionPhase: 0.19, layerSet: .complete)
            }, size: size)
            let coreBytes = pixels(visibleCore)
            // Full colour is the owner-selected amber: warm everywhere it is lit.
            var amber = 0, cold = 0
            for index in stride(from: 0, to: coreBytes.count, by: 4) {
                let red = Int(coreBytes[index]), green = Int(coreBytes[index+1]), blue = Int(coreBytes[index+2])
                guard max(red, green, blue) > 24 else { continue }
                if red + 3 < green || green + 3 < blue { cold += 1 }
                if red - blue > 50 { amber += 1 }
            }
            check(cold == 0, "Full-colour artwork must stay warm everywhere it is lit: \(cold) cold pixels")
            check(amber > 100, "Full-colour artwork must be visibly amber: \(amber)")

            // Accented and vibrant rendering keep only alpha, so that palette is monochrome.
            let accented = pixels(render(Accented(phase: 0.19), size: size))
            var channelSpread = 0
            for index in stride(from: 0, to: accented.count, by: 4) {
                let red = Int(accented[index]), green = Int(accented[index+1]), blue = Int(accented[index+2])
                channelSpread = max(channelSpread, max(red, green, blue) - min(red, green, blue))
            }
            // SwiftUI gradient/blur colour conversion has small 8-bit rounding
            // differences; this is not a native accented-mode test.
            print("\(name) accented max RGB spread=\(channelSpread)")
            check(channelSpread <= 4, "Accented render exceeded conversion tolerance: \(channelSpread)")

            let w = visibleCore.width
            for (label, data) in [("fullColor", coreBytes), ("accented", accented)] {
                let sides = max(mean(data, visibleCore, from: 0, to: w/3), mean(data, visibleCore, from: w*2/3, to: w))
                let centre = mean(data, visibleCore, from: w/3, to: w*2/3)
                print("\(name) \(label) centre=\(centre) sides=\(sides) centre/sides=\(centre/sides)")
                check(sides > 0.01 && centre > sides*3, "Centre must dominate non-empty sides")
            }
        }
        print("PASS: \(assertions) Neural Core native-render assertions; footprints, layers, telemetry independence, static fallback, phase invariance, loop closure, level brightness, transparency, amber and accented palettes and centre dominance. Native OS/animation/memory/energy acceptance remains separate.")
    }
}

/// The complete artwork in the palette used outside full-colour rendering.
private struct Accented: View {
    let phase: CGFloat
    var body: some View {
        ZStack {
            Color.black
            Canvas { context, size in
                let radius = min(size.height*0.325, size.width*0.22)
                let palette = JARVISNeuralCoreConnectome.Palette(usesFullColor: false)
                JARVISNeuralCoreConnectome.drawBackground(context: &context, size: size, radius: radius, palette: palette)
                JARVISNeuralCoreConnectome.drawScene(context: &context, size: size, radius: radius, palette: palette, phase: phase)
                JARVISNeuralCoreConnectome.drawForeground(context: &context, size: size, radius: radius, palette: palette)
            }
        }
    }
}
