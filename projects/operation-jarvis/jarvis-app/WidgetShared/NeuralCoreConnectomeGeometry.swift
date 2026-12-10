import SwiftUI

/// Deterministic geometry for the Connectome artwork. Every value derives from
/// fixed seeds, so the lattice is identical in every process and every scene.
/// Integer maths stays within 32 bits and real maths stays in `Double`, because
/// `Int` and `CGFloat` are both 32-bit on arm64_32 Apple Watch hardware.
enum JARVISNeuralCoreGeometry {
    static let tau = Double.pi * 2

    /// A fixed value in 0..<1 for an integer seed.
    static func seeded(_ seed: Int) -> Double {
        let value = sin(Double(seed) * 12.9898 + 78.233) * 43_758.5453
        return value - floor(value)
    }

    static func fraction(_ value: Double) -> Double { value - floor(value) }

    static func smooth(_ value: Double) -> Double {
        let t = min(max(value, 0), 1)
        return t * t * (3 - 2 * t)
    }

    static func mix(_ a: CGPoint, _ b: CGPoint, _ t: Double) -> CGPoint {
        CGPoint(x: Double(a.x) + (Double(b.x) - Double(a.x)) * t, y: Double(a.y) + (Double(b.y) - Double(a.y)) * t)
    }

    static func quadratic(_ a: CGPoint, _ control: CGPoint, _ b: CGPoint, _ t: Double) -> CGPoint {
        let k = 1 - t
        return CGPoint(
            x: k * k * Double(a.x) + 2 * k * t * Double(control.x) + t * t * Double(b.x),
            y: k * k * Double(a.y) + 2 * k * t * Double(control.y) + t * t * Double(b.y)
        )
    }

    private struct Generator {
        var state: UInt64
        mutating func next() -> Double {
            state &+= 0x9E37_79B9_7F4A_7C15
            var z = state
            z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
            z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
            z ^= z >> 31
            return Double(z >> 11) / 9_007_199_254_740_992
        }
        mutating func range(_ lower: Double, _ upper: Double) -> Double { lower + (upper - lower) * next() }
    }

    // MARK: Sphere

    struct Vector {
        var x, y, z: Double

        static func + (a: Vector, b: Vector) -> Vector { Vector(x: a.x + b.x, y: a.y + b.y, z: a.z + b.z) }
        static func * (a: Vector, s: Double) -> Vector { Vector(x: a.x * s, y: a.y * s, z: a.z * s) }

        func distance(to other: Vector) -> Double {
            let dx = x - other.x, dy = y - other.y, dz = z - other.z
            return (dx * dx + dy * dy + dz * dz).squareRoot()
        }

        var normalized: Vector {
            let length = max((x * x + y * y + z * z).squareRoot(), 1e-9)
            return self * (1 / length)
        }

        /// Rotation about the vertical axis.
        func turned(_ angle: Double) -> Vector {
            Vector(x: x * cos(angle) + z * sin(angle), y: y, z: -x * sin(angle) + z * cos(angle))
        }
    }

    struct Projected {
        let point: CGPoint
        /// 0 on the far side of the sphere, 1 nearest the viewer.
        let near: Double
    }

    /// A fixed three-quarter view with mild perspective.
    struct Camera {
        static let distance = 4.6
        let center: CGPoint
        let radius: Double
        private let cosYaw, sinYaw, cosTilt, sinTilt, cosRoll, sinRoll: Double

        init(center: CGPoint, radius: Double, yaw: Double, tilt: Double = -0.36, roll: Double = 0.12) {
            self.center = center
            self.radius = radius
            cosYaw = cos(yaw); sinYaw = sin(yaw)
            cosTilt = cos(tilt); sinTilt = sin(tilt)
            cosRoll = cos(roll); sinRoll = sin(roll)
        }

        func project(_ v: Vector) -> Projected {
            let x1 = v.x * cosYaw + v.z * sinYaw
            let z1 = -v.x * sinYaw + v.z * cosYaw
            let y2 = v.y * cosTilt - z1 * sinTilt
            let z2 = v.y * sinTilt + z1 * cosTilt
            let x3 = x1 * cosRoll - y2 * sinRoll
            let y3 = x1 * sinRoll + y2 * cosRoll
            let scale = Self.distance / (Self.distance - z2) * radius
            return Projected(
                point: CGPoint(x: Double(center.x) + x3 * scale, y: Double(center.y) - y3 * scale),
                near: JARVISNeuralCoreGeometry.smooth((z2 + 1) / 2)
            )
        }
    }

    /// Neurons on a unit sphere with rotational symmetry about the vertical
    /// axis. Turning the sphere by exactly one symmetry step per loop therefore
    /// reads as continuous rotation and still closes seamlessly.
    struct Lattice {
        struct Node {
            let position: Vector
            /// Which symmetric copy of the base wedge this node belongs to.
            let copy: Int
            let flares: Bool
            let flareSeed: Double
            /// An axon joins this node to the heart.
            let hasAxon: Bool
            let carriesSignal: Bool
            let signalSeed: Double
        }

        struct Edge {
            let a, b: Int
            /// Bows the link outward so it follows the sphere's surface.
            let control: Vector
            let copy: Int
            let fires: Bool
            let forward: Bool
            let seed: Double
        }

        let symmetry: Int
        let nodes: [Node]
        let edges: [Edge]

        /// A per-copy clock that closes across the symmetry step: the value for
        /// one copy at the end of a loop equals its neighbour's at the start.
        /// A lattice turning the other way passes the negated copy index.
        func clock(_ phase: Double, copy: Int, stride: Int, seed: Double) -> Double {
            JARVISNeuralCoreGeometry.fraction(
                phase * (1 + Double(stride) / Double(symmetry)) + Double(copy * stride) / Double(symmetry) + seed
            )
        }

        init(symmetry: Int, perWedge: Int, seed: UInt64, neighbors: Int, heightLimit: Double) {
            self.symmetry = symmetry
            let step = JARVISNeuralCoreGeometry.tau / Double(symmetry)
            var generator = Generator(state: seed)

            // Best-candidate sampling against every symmetric copy covers the
            // sphere evenly while staying organic.
            var base: [Vector] = []
            for _ in 0..<perWedge {
                var best = Vector(x: 1, y: 0, z: 0)
                var bestDistance = -1.0
                for _ in 0..<40 {
                    let y = generator.range(-heightLimit, heightLimit)
                    let longitude = generator.range(0, step)
                    let r = (1 - y * y).squareRoot()
                    let candidate = Vector(x: r * cos(longitude), y: y, z: r * sin(longitude))
                    var nearest = 2 * r * sin(.pi / Double(symmetry))
                    for placed in base {
                        for copy in 0..<symmetry {
                            nearest = min(nearest, candidate.distance(to: placed.turned(Double(copy) * step)))
                        }
                    }
                    if nearest > bestDistance {
                        bestDistance = nearest
                        best = candidate
                    }
                }
                base.append(best)
            }

            var positions: [Vector] = []
            for copy in 0..<symmetry {
                for wedge in 0..<perWedge { positions.append(base[wedge].turned(Double(copy) * step)) }
            }
            nodes = positions.indices.map { index in
                let wedge = index % perWedge
                return Node(
                    position: positions[index],
                    copy: index / perWedge,
                    flares: JARVISNeuralCoreGeometry.seeded(wedge + 520) < 0.45,
                    flareSeed: JARVISNeuralCoreGeometry.seeded(wedge + 500),
                    hasAxon: wedge % 3 == 0,
                    carriesSignal: JARVISNeuralCoreGeometry.seeded(wedge + 900) < 0.62,
                    signalSeed: JARVISNeuralCoreGeometry.seeded(wedge + 910)
                )
            }

            // Each neuron links to its nearest neighbours. Links are classed by
            // wedge pair and copy offset so every symmetric copy of a link
            // shares one seed and differs only by its copy index.
            var seen = Set<Int>()
            var links: [Edge] = []
            for i in positions.indices {
                let order = positions.indices
                    .filter { $0 != i }
                    .sorted { positions[$0].distance(to: positions[i]) < positions[$1].distance(to: positions[i]) }
                for j in order.prefix(neighbors) {
                    let low = min(i, j), high = max(i, j)
                    guard seen.insert(low * 10_000 + high).inserted else { continue }
                    var first = low, second = high
                    var offset = ((second / perWedge - first / perWedge) % symmetry + symmetry) % symmetry
                    if first % perWedge > second % perWedge
                        || (first % perWedge == second % perWedge && offset > symmetry / 2) {
                        swap(&first, &second)
                        offset = ((second / perWedge - first / perWedge) % symmetry + symmetry) % symmetry
                    }
                    let kind = ((first % perWedge) * perWedge + second % perWedge) * symmetry + offset
                    let a = positions[first], b = positions[second]
                    links.append(Edge(
                        a: first,
                        b: second,
                        control: (a + b).normalized * 2 + (a + b) * -0.5,
                        copy: first / perWedge,
                        fires: JARVISNeuralCoreGeometry.seeded(kind + 77) < 0.36,
                        forward: JARVISNeuralCoreGeometry.seeded(kind + 79) > 0.5,
                        seed: JARVISNeuralCoreGeometry.seeded(kind + 78)
                    ))
                }
            }
            edges = links
        }

        /// 119 neurons with sevenfold symmetry: one step is 51.4 degrees.
        static let shell = Lattice(symmetry: 7, perWedge: 17, seed: 0xA11CE, neighbors: 3, heightLimit: 0.95)
        /// A smaller kernel that turns the other way for parallax.
        static let kernel = Lattice(symmetry: 5, perWedge: 6, seed: 0xBEE5, neighbors: 2, heightLimit: 0.85)
    }

    // MARK: Dendrites

    /// One dendrite. Its resting stroke and its travelling light share this
    /// curve, so an impulse can never drift off its fibre.
    struct Fibre {
        let start, control1, control2, end: CGPoint
        let major: Bool
        let seed: Int
        /// -1 on the left of the core, +1 on the right.
        let side: Int

        func point(_ t: Double) -> CGPoint {
            let k = 1 - t
            let a = k * k * k, b = 3 * k * k * t, c = 3 * k * t * t, d = t * t * t
            return CGPoint(
                x: a * Double(start.x) + b * Double(control1.x) + c * Double(control2.x) + d * Double(end.x),
                y: a * Double(start.y) + b * Double(control1.y) + c * Double(control2.y) + d * Double(end.y)
            )
        }

        /// Unit direction of travel at `t`.
        func tangent(_ t: Double) -> (x: Double, y: Double) {
            let before = point(max(0, t - 0.01)), after = point(min(1, t + 0.01))
            let dx = Double(after.x - before.x), dy = Double(after.y - before.y)
            let length = max((dx * dx + dy * dy).squareRoot(), 0.0001)
            return (dx / length, dy / length)
        }

        var path: Path {
            var path = Path()
            path.move(to: start)
            path.addCurve(to: end, control1: control1, control2: control2)
            return path
        }
    }

    static let fibresPerSide = 14

    /// Fibres leave the core radially across a fan, then relax toward the
    /// edges. Those bound for the top-left stop short of the wordmark.
    static func fibres(size: CGSize, radius: Double) -> [Fibre] {
        let u = radius / 50
        let width = Double(size.width), height = Double(size.height)
        let cx = width / 2, cy = height / 2
        var result: [Fibre] = []
        result.reserveCapacity(fibresPerSide * 2)
        for side in [-1, 1] {
            let sign = Double(side)
            for index in 0..<fibresPerSide {
                let seed = 100 + index * 17 + (side == -1 ? 4_000 : 6_000)
                let h1 = seeded(seed), h2 = seeded(seed + 1), h3 = seeded(seed + 2)
                let spread = (Double(index) + 0.5) / Double(fibresPerSide) * 2 - 1 + (h1 - 0.5) * 0.10
                let angle = spread * 0.98
                let dx = sign * cos(angle), dy = sin(angle)
                let start = CGPoint(x: cx + dx * radius * 0.98, y: cy + dy * radius * 0.98)
                var reach = (width / 2 - 5 * u) * (0.84 + 0.16 * h2)
                let endY = cy + spread * (height / 2 - 13 * u) * (0.80 + 0.20 * h3) + (h2 - 0.5) * 9 * u
                if side == -1, endY < 35 * u { reach = min(reach, width / 2 - (72 + 14 * h3) * u) }
                let end = CGPoint(x: cx + sign * reach, y: endY)
                result.append(Fibre(
                    start: start,
                    control1: CGPoint(x: Double(start.x) + dx * radius * 0.72, y: Double(start.y) + dy * radius * 0.72),
                    control2: CGPoint(x: Double(end.x) - sign * radius * (0.75 + 0.35 * h1), y: endY + (h3 - 0.5) * radius * 0.55),
                    end: end,
                    major: index % 4 == 1,
                    seed: seed,
                    side: side
                ))
            }
        }
        return result
    }

    // MARK: Batching

    /// Collects same-styled marks into one path per band, so a scene archives a
    /// few dozen fills and strokes instead of several hundred.
    struct Bands {
        private var paths: [Path]

        init(_ count: Int) { paths = Array(repeating: Path(), count: count) }

        private func index(_ unit: Double) -> Int {
            min(paths.count - 1, max(0, Int(unit * Double(paths.count))))
        }

        mutating func dot(_ center: CGPoint, radius: Double, unit: Double) {
            let r = CGFloat(radius)
            paths[index(unit)].addEllipse(in: CGRect(x: center.x - r, y: center.y - r, width: r * 2, height: r * 2))
        }

        mutating func line(_ a: CGPoint, _ b: CGPoint, unit: Double) {
            let band = index(unit)
            paths[band].move(to: a)
            paths[band].addLine(to: b)
        }

        mutating func curve(_ a: CGPoint, _ b: CGPoint, control: CGPoint, unit: Double) {
            let band = index(unit)
            paths[band].move(to: a)
            paths[band].addQuadCurve(to: b, control: control)
        }

        mutating func addPath(_ path: Path, unit: Double) {
            paths[index(unit)].addPath(path)
        }

        /// Visits each non-empty band with the value at its middle.
        func forEach(_ body: (Path, Double) -> Void) {
            for (band, path) in paths.enumerated() where !path.isEmpty {
                body(path, (Double(band) + 0.5) / Double(paths.count))
            }
        }
    }
}
