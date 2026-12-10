import SwiftUI

/// Owner-selected Connectome: a neural lattice on a true sphere that turns one
/// symmetry step per loop around a lit heart, with impulses travelling in along
/// the left dendrites and out along the right.
///
/// The artwork is decoration only. It reads no live state and no clock: every
/// value derives from the selected scene and fixed seeds, so any frame the
/// system freezes on is a finished picture.
///
/// The three layers match the selector stack. The background and foreground
/// never change, are hoisted once, and may blur. The scene layer is drawn for
/// every selected scene, so it never blurs, batches same-styled marks into
/// single paths, and places shared unit ramps by transform instead of
/// archiving a distinct gradient for every mark in every scene.
enum JARVISNeuralCoreConnectome {
    private typealias Geometry = JARVISNeuralCoreGeometry

    struct Palette {
        /// White-hot nucleus and impulse heads.
        let hot: Color
        /// Brightest structure, and the wordmark.
        let bright: Color
        /// Main structure lines.
        let line: Color
        /// Receding structure.
        let soft: Color
        /// Bloom and halos.
        let glow: Color
        /// Glow warmed toward white, for light close to the heart.
        let ember: Color
        let heart: Color

        /// Unit ramps shared by every scene. Position, size and strength are
        /// applied at draw time, never baked into a new gradient.
        let haloShading: GraphicsContext.Shading
        let emberShading: GraphicsContext.Shading
        let nucleusShading: GraphicsContext.Shading
        let tailShading: GraphicsContext.Shading

        private init(hot: Color, bright: Color, line: Color, soft: Color, glow: Color, ember: Color, heart: Color) {
            self.hot = hot
            self.bright = bright
            self.line = line
            self.soft = soft
            self.glow = glow
            self.ember = ember
            self.heart = heart
            haloShading = Self.unitRamp(glow, power: 2.0, stops: 5)
            emberShading = Self.unitRamp(ember, power: 2.2, stops: 10)
            nucleusShading = Self.unitRamp(hot, power: 1.6, stops: 10)
            tailShading = .linearGradient(
                Gradient(colors: [hot.opacity(0.92), .clear]),
                startPoint: .zero, endPoint: CGPoint(x: 1, y: 0)
            )
        }

        private static func unitRamp(_ color: Color, power: Double, stops: Int) -> GraphicsContext.Shading {
            .radialGradient(falloff(color, strength: 1, power: power, stops: stops), center: .zero, startRadius: 0, endRadius: 1)
        }

        static func falloff(_ color: Color, strength: Double, power: Double, stops: Int = 10) -> Gradient {
            Gradient(stops: (0...stops).map { index in
                let t = Double(index) / Double(stops)
                return .init(color: color.opacity(strength * pow(1 - t, power)), location: CGFloat(t))
            })
        }

        /// The original Neural Core silver-white, unchanged: only the shipping
        /// monochrome values (white, 0.98, 0.80, 0.62), each role at the grey
        /// that matches its tuned brightness.
        private static let silver = Palette(
            hot: .white,
            bright: Color(white: 0.98),
            line: Color(white: 0.80),
            soft: Color(white: 0.62),
            glow: Color(white: 0.62),
            ember: Color(white: 0.80),
            heart: Color(white: 0.80)
        )

        /// Accented and vibrant rendering keep only alpha, so every role is the
        /// system primary colour at its own strength.
        private static let accented = Palette(
            hot: .primary,
            bright: .primary,
            line: .primary.opacity(0.82),
            soft: .primary.opacity(0.64),
            glow: .primary,
            ember: .primary,
            heart: .primary
        )

        init(usesFullColor: Bool) {
            self = usesFullColor ? Self.silver : Self.accented
        }
    }

    private static func round(_ width: Double) -> StrokeStyle {
        StrokeStyle(lineWidth: CGFloat(width), lineCap: .round, lineJoin: .round)
    }

    private static func disc(_ center: CGPoint, _ radius: Double) -> Path {
        let r = CGFloat(radius)
        return Path(ellipseIn: CGRect(x: center.x - r, y: center.y - r, width: r * 2, height: r * 2))
    }

    // MARK: Static layers

    /// Dendrites and the light behind the lattice. Drawn once, behind the
    /// selector stack.
    static func drawBackground(context: inout GraphicsContext, size: CGSize, radius: CGFloat, palette: Palette) {
        guard radius > 0 else { return }
        let R = Double(radius)
        let center = CGPoint(x: size.width / 2, y: size.height / 2)
        drawDendrites(context: &context, size: size, radius: R, palette: palette)
        for (reach, color, strength, power) in [
            (2.3, palette.glow, 0.11, 2.0), (1.08, palette.glow, 0.20, 1.7), (0.46, palette.heart, 0.36, 2.0),
        ] {
            context.fill(
                disc(center, R * reach),
                with: .radialGradient(Palette.falloff(color, strength: strength, power: power),
                                      center: center, startRadius: 0, endRadius: CGFloat(R * reach))
            )
        }
    }

    /// The glass limb that makes the lattice read as a contained sphere. Drawn
    /// once, in front of the selector stack.
    static func drawForeground(context: inout GraphicsContext, size: CGSize, radius: CGFloat, palette: Palette) {
        guard radius > 0 else { return }
        let R = Double(radius), u = R / 50
        let center = CGPoint(x: size.width / 2, y: size.height / 2)
        context.fill(disc(center, R), with: .radialGradient(
            Gradient(stops: [
                .init(color: .clear, location: 0), .init(color: .clear, location: 0.80),
                .init(color: palette.glow.opacity(0.13), location: 0.975),
                .init(color: palette.glow.opacity(0.03), location: 1),
            ]), center: center, startRadius: 0, endRadius: radius))
        context.stroke(disc(center, R), with: .color(palette.line.opacity(0.26)), lineWidth: CGFloat(0.5 * u))
    }

    private static func drawDendrites(context: inout GraphicsContext, size: CGSize, radius R: Double, palette: Palette) {
        let u = R / 50
        let width = Double(size.width), height = Double(size.height)
        for fibre in Geometry.fibres(size: size, radius: R) {
            let alpha = fibre.major ? 0.58 : 0.16 + 0.22 * Geometry.seeded(fibre.seed + 9)
            let shading = GraphicsContext.Shading.linearGradient(
                Gradient(stops: [
                    .init(color: palette.bright.opacity(alpha), location: 0),
                    .init(color: palette.line.opacity(alpha * 0.80), location: 0.30),
                    .init(color: palette.soft.opacity(alpha * 0.42), location: 0.70),
                    .init(color: .clear, location: 1),
                ]), startPoint: fibre.start, endPoint: fibre.end)
            let path = fibre.path
            if fibre.major {
                var soft = context
                soft.addFilter(.blur(radius: CGFloat(1.8 * u)))
                soft.opacity = 0.55
                soft.stroke(path, with: shading, style: round(1.3 * u))
                // Taper: a thicker root that thins along the fibre.
                context.stroke(path.trimmedPath(from: 0, to: 0.16), with: shading, style: round(0.95 * u))
                context.stroke(path.trimmedPath(from: 0, to: 0.40), with: shading, style: round(0.70 * u))
            }
            context.stroke(path, with: shading, style: round((fibre.major ? 0.46 : 0.27) * u))

            // Forks leave along the fibre's own direction, alternating sides.
            let forks: [Double] = fibre.major ? [0.34, 0.50, 0.66, 0.80] : [0.46, 0.68]
            for (index, at) in forks.enumerated() {
                let seed = fibre.seed + 40 + index * 7
                let root = fibre.point(at)
                let along = fibre.tangent(at)
                let turn = (0.34 + 0.40 * Geometry.seeded(seed)) * ((index + fibre.seed) % 2 == 0 ? 1 : -1)
                let bx = along.x * cos(turn) - along.y * sin(turn)
                let by = along.x * sin(turn) + along.y * cos(turn)
                let length = R * (0.30 + 0.42 * Geometry.seeded(seed + 1)) * (1.15 - at * 0.5)
                let tip = CGPoint(x: Double(root.x) + bx * length, y: Double(root.y) + by * length)
                let control = CGPoint(x: Double(root.x) + along.x * length * 0.55, y: Double(root.y) + along.y * length * 0.55)
                let fade = (1 - at) * 0.9 + 0.1
                var fork = Path()
                fork.move(to: root)
                fork.addQuadCurve(to: tip, control: control)
                context.stroke(fork, with: .linearGradient(
                    Gradient(colors: [palette.line.opacity(alpha * 0.75 * fade), palette.soft.opacity(alpha * 0.20 * fade)]),
                    startPoint: root, endPoint: tip), style: round((fibre.major ? 0.36 : 0.26) * u))
                if fibre.major || index == 0 {
                    context.fill(disc(tip, (0.42 + 0.40 * Geometry.seeded(seed + 2)) * u),
                                 with: .color(palette.bright.opacity(alpha * (0.55 + 0.6 * fade))))
                }
                guard fibre.major else { continue }
                context.fill(disc(root, 0.50 * u), with: .color(palette.bright.opacity(alpha * 0.85)))
                // One finer twig per fork.
                let origin = Geometry.quadratic(root, control, tip, 0.55)
                let lean = turn > 0 ? -1.0 : 1.0
                let end = CGPoint(
                    x: Double(origin.x) + (bx * 0.6 + along.x * 0.4) * length * 0.45 + along.y * length * 0.20 * lean,
                    y: Double(origin.y) + (by * 0.6 + along.y * 0.4) * length * 0.45 - along.x * length * 0.20 * lean
                )
                var twig = Path()
                twig.move(to: origin)
                twig.addQuadCurve(to: end, control: CGPoint(
                    x: (Double(origin.x) + Double(end.x)) / 2 + along.x * 2 * u,
                    y: (Double(origin.y) + Double(end.y)) / 2 + along.y * 2 * u
                ))
                context.stroke(twig, with: .color(palette.soft.opacity(alpha * 0.34 * fade)), style: round(0.24 * u))
                context.fill(disc(end, 0.34 * u), with: .color(palette.line.opacity(alpha * 0.6 * fade)))
            }
        }
        // Sparse dust so the outer field is not dead black.
        for side in [-1.0, 1.0] {
            for index in 0..<16 {
                let seed = index * 13 + (side < 0 ? 8_100 : 8_700)
                let point = CGPoint(
                    x: width / 2 + side * (R * 1.25 + Geometry.seeded(seed) * (width / 2 - R * 1.35)),
                    y: height / 2 + (Geometry.seeded(seed + 1) - 0.5) * (height - 26 * u)
                )
                context.fill(disc(point, (0.22 + 0.34 * Geometry.seeded(seed + 2)) * u),
                             with: .color(palette.line.opacity(0.10 + 0.22 * Geometry.seeded(seed + 3))))
            }
        }
    }

    // MARK: Scene layer

    private struct Halo {
        let point: CGPoint
        let radius: Double
        let strength: Double
    }

    private static let unitDisc = Path(ellipseIn: CGRect(x: -1, y: -1, width: 2, height: 2))

    /// Places a shared unit ramp. The copy carries the transform and strength.
    private static func glow(_ context: GraphicsContext, at point: CGPoint, radius: Double, strength: Double,
                             shading: GraphicsContext.Shading) {
        guard radius > 0, strength > 0.02 else { return }
        var local = context
        local.opacity *= min(1, strength)
        local.translateBy(x: point.x, y: point.y)
        local.scaleBy(x: CGFloat(radius), y: CGFloat(radius))
        local.fill(unitDisc, with: shading)
    }

    /// Everything that moves. `phase` runs 0..<1 over the two-second loop and
    /// the picture at 1 equals the picture at 0.
    static func drawScene(context: inout GraphicsContext, size: CGSize, radius: CGFloat, palette: Palette, phase rawPhase: CGFloat) {
        guard radius > 0, rawPhase.isFinite else { return }
        let phase = Geometry.fraction(Double(rawPhase))
        let R = Double(radius), u = R / 50
        let center = CGPoint(x: size.width / 2, y: size.height / 2)
        var halos: [Halo] = []
        // Enough bands that a mark crossing from one to the next never visibly steps.
        var brightDots = Geometry.Bands(12)
        var hotDots = Geometry.Bands(10)

        drawImpulses(context: &context, size: size, radius: R, palette: palette, phase: phase, halos: &halos, hotDots: &hotDots)

        // Inner kernel, turning against the shell for parallax.
        let kernel = Geometry.Lattice.kernel
        let kernelCamera = Geometry.Camera(center: center, radius: R * 0.50, yaw: -phase * Geometry.tau / Double(kernel.symmetry) + 0.4)
        let kernelPoints = kernel.nodes.map { kernelCamera.project($0.position) }
        var kernelLines = Geometry.Bands(5)
        for edge in kernel.edges {
            let a = kernelPoints[edge.a], b = kernelPoints[edge.b]
            kernelLines.line(a.point, b.point, unit: (a.near + b.near) / 2)
        }
        kernelLines.forEach { path, near in
            context.stroke(path, with: .color(palette.line.opacity(0.06 + 0.30 * near)), style: round((0.24 + 0.26 * near) * u))
        }
        for projected in kernelPoints {
            brightDots.dot(projected.point, radius: (0.34 + 0.50 * projected.near) * u, unit: 0.16 + 0.60 * projected.near)
        }

        // Outer shell: one symmetry step per loop.
        let shell = Geometry.Lattice.shell
        let camera = Geometry.Camera(center: center, radius: R * 0.97, yaw: phase * Geometry.tau / Double(shell.symmetry))
        let points = shell.nodes.map { camera.project($0.position) }

        // Axons from the heart to every third neuron, some carrying a signal in.
        var axons = Geometry.Bands(6)
        for (index, node) in shell.nodes.enumerated() where node.hasAxon {
            let projected = points[index]
            axons.line(Geometry.mix(center, projected.point, 0.16), projected.point, unit: projected.near)
            guard node.carriesSignal else { continue }
            let progress = shell.clock(phase, copy: node.copy, stride: 3, seed: node.signalSeed)
            guard progress < 0.6 else { continue }
            let travel = progress / 0.6
            let envelope = sin(travel * .pi) * (0.25 + 0.75 * projected.near)
            for step in 0..<4 {
                let t = 1 - travel * 0.84 + Double(step) * 0.045
                guard t <= 1 else { continue }
                hotDots.dot(Geometry.mix(center, projected.point, t),
                            radius: (step == 0 ? 0.80 : 0.50) * u * (0.6 + 0.4 * projected.near),
                            unit: envelope * pow(1 - Double(step) / 4, 1.6))
            }
        }
        axons.forEach { path, near in
            context.stroke(path, with: .color(palette.line.opacity(0.06 + 0.24 * near)), style: round((0.26 + 0.26 * near) * u))
        }

        // Links hug the sphere and fade with depth; a third of them fire.
        var links = Geometry.Bands(12)
        for edge in shell.edges {
            let a = points[edge.a], b = points[edge.b]
            let control = camera.project(edge.control).point
            let near = (a.near + b.near) / 2
            links.curve(a.point, b.point, control: control, unit: near)
            guard edge.fires else { continue }
            let progress = shell.clock(phase, copy: edge.copy, stride: 2, seed: edge.seed)
            guard progress < 0.5 else { continue }
            let travel = progress / 0.5
            let head = edge.forward ? travel : 1 - travel
            let envelope = sin(travel * .pi) * (0.25 + 0.75 * near)
            for step in 0..<4 {
                let t = head + (edge.forward ? -1 : 1) * Double(step) * 0.11
                guard t >= 0, t <= 1 else { continue }
                let point = Geometry.quadratic(a.point, control, b.point, t)
                if step == 0 { halos.append(Halo(point: point, radius: 4.2 * u, strength: envelope * 0.42)) }
                hotDots.dot(point, radius: (step == 0 ? 1.0 : 0.62) * u, unit: envelope * pow(1 - Double(step) / 4, 1.5))
            }
        }
        links.forEach { path, near in
            context.stroke(path, with: .color(palette.line.opacity(0.035 + 0.60 * near * near)), style: round((0.24 + 0.50 * near) * u))
        }

        // Neurons grow and brighten toward the viewer; some flare.
        for (index, node) in shell.nodes.enumerated() {
            let projected = points[index]
            var flare = 0.0
            if node.flares {
                flare = pow(max(0, sin(shell.clock(phase, copy: node.copy, stride: 3, seed: node.flareSeed) * .pi)), 6)
            }
            let dotRadius = (0.42 + 0.78 * projected.near + 0.55 * flare) * u
            let strength = 0.12 + 0.74 * pow(projected.near, 1.4) + 0.3 * flare
            if flare > 0.15 {
                halos.append(Halo(point: projected.point, radius: dotRadius * 4.5, strength: flare * 0.40 * (0.3 + 0.7 * projected.near)))
            }
            if flare > 0.3 {
                hotDots.dot(projected.point, radius: dotRadius, unit: strength)
            } else {
                brightDots.dot(projected.point, radius: dotRadius, unit: strength)
            }
        }

        // Halos sit above the structure and beneath the points that cast them.
        for halo in halos {
            glow(context, at: halo.point, radius: halo.radius, strength: halo.strength, shading: palette.haloShading)
        }
        brightDots.forEach { path, strength in context.fill(path, with: .color(palette.bright.opacity(strength))) }
        hotDots.forEach { path, strength in context.fill(path, with: .color(palette.hot.opacity(strength))) }

        drawHeart(context: &context, center: center, radius: R, palette: palette, phase: phase)
    }

    /// Light travelling along the dendrites: toward the core on the left and
    /// away from it on the right, so signal visibly passes through the mind.
    private static func drawImpulses(context: inout GraphicsContext, size: CGSize, radius R: Double, palette: Palette,
                                     phase: Double, halos: inout [Halo], hotDots: inout Geometry.Bands) {
        let u = R / 50
        var underGlow = Geometry.Bands(3)
        for (index, fibre) in Geometry.fibres(size: size, radius: R).enumerated() where fibre.major || index % 3 == 1 {
            let progress = Geometry.fraction(phase + Geometry.seeded(fibre.seed + 300))
            // Fade at both ends of the journey so the wrap is never a jump.
            let envelope = min(1, progress / 0.13, (1 - progress) / 0.13)
            guard envelope > 0.02 else { continue }
            let inward = fibre.side == -1
            let head = inward ? 0.94 - progress * 0.86 : 0.06 + progress * 0.86
            let tail = min(1, max(0, head + (inward ? 1 : -1) * (fibre.major ? 0.17 : 0.12)))
            let origin = fibre.point(head), far = fibre.point(tail)
            let dx = Double(far.x - origin.x), dy = Double(far.y - origin.y)
            let lengthSquared = dx * dx + dy * dy
            guard lengthSquared > 0 else { continue }
            let length = lengthSquared.squareRoot()

            // The trail in the unit space of its own chord, so every trail can
            // use the one shared ramp.
            var trail = Path(), local = Path()
            trail.move(to: origin)
            local.move(to: .zero)
            for segment in 1...6 {
                let point = fibre.point(head + (tail - head) * Double(segment) / 6)
                let x = Double(point.x - origin.x), y = Double(point.y - origin.y)
                trail.addLine(to: point)
                local.addLine(to: CGPoint(x: (x * dx + y * dy) / lengthSquared, y: (y * dx - x * dy) / lengthSquared))
            }
            if fibre.major { underGlow.addPath(trail, unit: envelope) }
            var pulse = context
            pulse.opacity *= envelope
            pulse.translateBy(x: origin.x, y: origin.y)
            pulse.rotate(by: .radians(atan2(dy, dx)))
            pulse.scaleBy(x: CGFloat(length), y: CGFloat(length))
            pulse.stroke(local, with: palette.tailShading, style: round((fibre.major ? 0.85 : 0.6) * u / length))

            let headRadius = (fibre.major ? 1.0 : 0.75) * u
            halos.append(Halo(point: origin, radius: headRadius * 4.2, strength: envelope * 0.95 * 0.34))
            hotDots.dot(origin, radius: headRadius, unit: envelope * 0.95)
        }
        underGlow.forEach { path, envelope in
            context.stroke(path, with: .color(palette.glow.opacity(0.07 * envelope)), style: round(2.0 * u))
        }
    }

    /// Two beats per loop: a shockwave, the turning iris and the nucleus.
    private static func drawHeart(context: inout GraphicsContext, center: CGPoint, radius R: Double, palette: Palette, phase: Double) {
        let u = R / 50
        let beat = Geometry.fraction(phase * 2)
        let shock = disc(center, R * (0.16 + 1.03 * pow(beat, 0.72)))
        let shockStrength = pow(1 - beat, 2.2) * 0.55
        context.stroke(shock, with: .color(palette.glow.opacity(shockStrength * 0.30)), lineWidth: CGFloat(3.4 * u))
        context.stroke(shock, with: .color(palette.bright.opacity(shockStrength)), lineWidth: CGFloat((1.1 - 0.6 * beat) * u))

        // The ring-and-arc iris carried over from the previous core. Two arcs
        // half a turn apart advance half a turn per loop, so they swap places.
        context.stroke(disc(center, R * 0.20), with: .color(palette.line.opacity(0.50)), lineWidth: CGFloat(0.5 * u))
        var arcs = Path()
        for index in 0..<2 {
            let start = phase * .pi + Double(index) * .pi
            var arc = Path()
            arc.addArc(center: center, radius: CGFloat(R * 0.255), startAngle: .radians(start), endAngle: .radians(start + 1.15), clockwise: false)
            arcs.addPath(arc)
        }
        context.stroke(arcs, with: .color(palette.glow.opacity(0.16)), style: round(3.0 * u))
        context.stroke(arcs, with: .color(palette.bright.opacity(0.92)), style: round(0.9 * u))

        // Sharp attack, slow decay: a heartbeat rather than a sine wobble.
        let pulse = exp(-4.5 * beat)
        let nucleus = R * 0.105 * (1 + 0.14 * pulse)
        glow(context, at: center, radius: nucleus * 5.2, strength: 0.30 + 0.38 * pulse, shading: palette.emberShading)
        glow(context, at: center, radius: nucleus * 2.3, strength: 0.50 + 0.40 * pulse, shading: palette.nucleusShading)
        context.fill(disc(center, nucleus), with: .color(palette.hot.opacity(0.98)))
    }
}
