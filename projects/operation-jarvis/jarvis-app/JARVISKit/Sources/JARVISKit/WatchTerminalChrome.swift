import Foundation

/// Visibility rules for the Watch terminal's header (title, session indicators,
/// status and speech button) and input dock. The terminal is immersive by
/// default: a tap shows both briefly, and they auto-hide so terminal text can
/// use the whole display. Conditions that need the controls pin them visible.
public struct WatchTerminalChromeState: Equatable, Sendable {
    /// The user (or a presentation event) asked for the controls.
    public var requested: Bool
    /// Brief title-only reveal after switching sessions.
    public var headerFlash: Bool
    public var keyPaletteOpen: Bool
    /// Ctrl latched, input sending, or backspaces in flight.
    public var inputPending: Bool
    /// The user-started speech is playing; its stop button lives in the header.
    public var speechPlaying: Bool
    /// The terminal is not live (offline, connecting or not configured).
    public var statusNeedsAttention: Bool
    public var voiceOverEnabled: Bool
    /// Always-On (wrist down): no interaction is possible, so maximise text.
    public var luminanceReduced: Bool

    public init(
        requested: Bool = false,
        headerFlash: Bool = false,
        keyPaletteOpen: Bool = false,
        inputPending: Bool = false,
        speechPlaying: Bool = false,
        statusNeedsAttention: Bool = false,
        voiceOverEnabled: Bool = false,
        luminanceReduced: Bool = false
    ) {
        self.requested = requested
        self.headerFlash = headerFlash
        self.keyPaletteOpen = keyPaletteOpen
        self.inputPending = inputPending
        self.speechPlaying = speechPlaying
        self.statusNeedsAttention = statusNeedsAttention
        self.voiceOverEnabled = voiceOverEnabled
        self.luminanceReduced = luminanceReduced
    }

    public var dockPinned: Bool { keyPaletteOpen || inputPending }
    public var headerPinned: Bool { speechPlaying || statusNeedsAttention }

    public var showsDock: Bool {
        if voiceOverEnabled { return true }
        if luminanceReduced { return false }
        return requested || dockPinned
    }

    public var showsHeader: Bool {
        if voiceOverEnabled { return true }
        if luminanceReduced { return false }
        return requested || headerFlash || headerPinned
    }

    /// Compact session/status/scroll hints replace the header while it is hidden.
    public var showsHints: Bool { !showsHeader }
}

public enum WatchTerminalChromeTiming {
    /// Idle time before tapped-in controls hide again; any control use resets it.
    public static let autoHideSeconds = 4.0
    /// After Enter, hide quickly so the response is readable.
    public static let afterSubmitSeconds = 1.5
    /// Opening the terminal (including from a notification) shows controls once.
    public static let presentationSeconds = 3.0
    /// Switching sessions reveals only the title.
    public static let sessionFlashSeconds = 1.5
}
