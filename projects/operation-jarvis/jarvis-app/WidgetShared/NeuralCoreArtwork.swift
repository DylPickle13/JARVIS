import SwiftUI
import WidgetKit
import JARVISKit

enum JARVISNeuralCoreLayout {
    case phone
    case watch

    /// Both widgets use one canonical Connectome design. Only the surrounding
    /// surface size and selector cadence differ between iPhone and Watch.
    var radiusFactor: CGFloat { 0.325 }

    private var referenceRadius: CGFloat { 50 }

    /// One design unit: a point on the iPhone medium widget.
    func visualScale(for radius: CGFloat) -> CGFloat {
        radius / referenceRadius
    }

    var continuousFrameCount: Int {
        self == .watch
            ? JARVISNeuralCoreMotion.watchContinuousFrameCount
            : JARVISNeuralCoreMotion.phoneContinuousFrameCount
    }
}

enum JARVISNeuralCoreArtworkLayerSet {
    case complete
    case staticBackground
    case phaseArtwork
    case staticForeground
}

/// One complete native-vector frame for the iPhone medium widget and Watch
/// rectangular complication. Every phase is independently balanced because
/// the system may freeze or suppress the timer-text frame selector at any time.
/// Telemetry feeds the spoken accessibility label only; nothing drawn depends on it.
struct JARVISNeuralCoreArtwork: View {
    let telemetry: JARVISNeuralCoreTelemetry
    let layout: JARVISNeuralCoreLayout
    let motionPhase: Double
    let allowsMotion: Bool
    let hidesAccessibility: Bool
    let layerSet: JARVISNeuralCoreArtworkLayerSet
    let includesWordmark: Bool

    init(
        telemetry: JARVISNeuralCoreTelemetry,
        layout: JARVISNeuralCoreLayout,
        motionPhase: Double,
        allowsMotion: Bool,
        hidesAccessibility: Bool = false,
        layerSet: JARVISNeuralCoreArtworkLayerSet = .complete,
        includesWordmark: Bool = true
    ) {
        self.telemetry = telemetry
        self.layout = layout
        self.motionPhase = motionPhase
        self.allowsMotion = allowsMotion
        self.hidesAccessibility = hidesAccessibility
        self.layerSet = layerSet
        self.includesWordmark = includesWordmark
    }

    @Environment(\.widgetRenderingMode) private var renderingMode
    @Environment(\.isLuminanceReduced) private var isLuminanceReduced
    @Environment(\.accessibilityReduceMotion) private var accessibilityReduceMotion

    private var usesFullColor: Bool {
        // Do not author an extra Always-On luminance reduction. The system owns
        // actual display luminance; this flag only follows the rendering mode.
        renderingMode == .fullColor
    }

    private var motionEnabled: Bool {
        JARVISNeuralCoreArtworkMotionPolicy.isMotionEnabled(
            allowsMotion: allowsMotion,
            isLuminanceReduced: isLuminanceReduced,
            accessibilityReduceMotion: accessibilityReduceMotion
        )
    }

    private var renderedPhase: Double {
        motionEnabled ? motionPhase : JARVISNeuralCoreMotion.staticPhase
    }

    private var palette: JARVISNeuralCoreConnectome.Palette {
        JARVISNeuralCoreConnectome.Palette(usesFullColor: usesFullColor)
    }

    var body: some View {
        GeometryReader { _ in
            let phase = CGFloat(renderedPhase)

            ZStack(alignment: .topLeading) {
                JARVISNeuralCoreCanvas(
                    layout: layout,
                    phase: phase,
                    palette: palette,
                    layerSet: layerSet
                )
                .contentTransition(.interpolate)
                .widgetAccentable()

                if includesWordmark {
                    JARVISNeuralCoreWordmark(layout: layout)
                }
            }
            .clipped()
            .animation(
                motionEnabled
                    ? .linear(duration: JARVISNeuralCoreMotion.transitionDuration)
                    : nil,
                value: renderedPhase
            )
            .transaction { transaction in
                if !motionEnabled {
                    transaction.disablesAnimations = true
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(JARVISNeuralCoreAccessibility.label(for: telemetry))
            .accessibilityHint(JARVISNeuralCoreAccessibility.hint(for: layout))
            .accessibilityHidden(hidesAccessibility)
        }
    }
}

/// A lightweight internal frame used by the phone timer-mask stack. The outer
/// continuous artwork owns geometry, animation, transactions, accessibility,
/// and its single wordmark instead of serializing those wrappers 60 times.
struct JARVISNeuralCoreFrameArtwork: View {
    let layout: JARVISNeuralCoreLayout
    let motionPhase: Double
    let layerSet: JARVISNeuralCoreArtworkLayerSet

    @Environment(\.widgetRenderingMode) private var renderingMode

    private var palette: JARVISNeuralCoreConnectome.Palette {
        JARVISNeuralCoreConnectome.Palette(usesFullColor: renderingMode == .fullColor)
    }

    var body: some View {
        JARVISNeuralCoreCanvas(
            layout: layout,
            phase: CGFloat(motionPhase),
            palette: palette,
            layerSet: layerSet
        )
        .widgetAccentable(true)
        .clipped()
    }
}

struct JARVISNeuralCoreWordmark: View {
    let layout: JARVISNeuralCoreLayout

    @Environment(\.widgetRenderingMode) private var renderingMode

    private var palette: JARVISNeuralCoreConnectome.Palette {
        JARVISNeuralCoreConnectome.Palette(usesFullColor: renderingMode == .fullColor)
    }

    var body: some View {
        GeometryReader { geometry in
            let radius = min(
                geometry.size.height * layout.radiusFactor,
                geometry.size.width * 0.22
            )
            let scale = layout.visualScale(for: radius)

            Text("JARVIS")
                .font(.system(
                    size: 12 * scale,
                    weight: .bold,
                    design: .default
                ))
                .tracking(1.5 * scale)
                .foregroundStyle(palette.bright)
                .padding(.leading, 15 * scale)
                .padding(.top, 12.5 * scale)
                .widgetAccentable()
                // The brand label is public decoration, never telemetry.
                // Keep it visible if WidgetKit redacts stale snapshots.
                .unredacted()
        }
    }
}

enum JARVISNeuralCoreAccessibility {
    static func label(for telemetry: JARVISNeuralCoreTelemetry) -> String {
        guard !telemetry.signalLost else { return "JARVIS, signal lost" }
        var values = ["JARVIS online"]
        if let sessions = telemetry.piSessions {
            values.append("\(sessions) active Pi \(sessions == 1 ? "session" : "sessions")")
        }
        let plugsOn = telemetry.plugStates.filter { $0 == .on }.count
        values.append("\(plugsOn) plugs on")
        if let quota = telemetry.codexRemainingPercent {
            values.append("Codex \(Int(quota.rounded())) percent remaining")
        }
        if let pm25 = telemetry.pm25 {
            values.append("PM 2.5 is \(pm25)")
        }
        return values.joined(separator: ", ")
    }

    static func hint(for layout: JARVISNeuralCoreLayout) -> String {
        layout == .phone ? "Opens the JARVIS dashboard" : "Opens the JARVIS Pi terminal"
    }
}

/// Dispatches the Connectome layers. The artwork is the same on both surfaces
/// and takes no live state: only the selected scene changes what is drawn.
private struct JARVISNeuralCoreCanvas: View {
    let layout: JARVISNeuralCoreLayout
    let phase: CGFloat
    let palette: JARVISNeuralCoreConnectome.Palette
    let layerSet: JARVISNeuralCoreArtworkLayerSet

    var body: some View {
        Canvas { context, size in
            let radius = min(size.height * layout.radiusFactor, size.width * 0.22)

            switch layerSet {
            case .complete:
                JARVISNeuralCoreConnectome.drawBackground(context: &context, size: size, radius: radius, palette: palette)
                JARVISNeuralCoreConnectome.drawScene(context: &context, size: size, radius: radius, palette: palette, phase: phase)
                JARVISNeuralCoreConnectome.drawForeground(context: &context, size: size, radius: radius, palette: palette)
            case .staticBackground:
                // Dendrites and bloom are hoisted once behind the selector stack.
                JARVISNeuralCoreConnectome.drawBackground(context: &context, size: size, radius: radius, palette: palette)
            case .phaseArtwork:
                JARVISNeuralCoreConnectome.drawScene(context: &context, size: size, radius: radius, palette: palette, phase: phase)
            case .staticForeground:
                // The glass limb follows the moving lattice, but precedes the wordmark.
                JARVISNeuralCoreConnectome.drawForeground(context: &context, size: size, radius: radius, palette: palette)
            }
        }
    }
}
