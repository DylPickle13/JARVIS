#!/usr/bin/env python3
"""Static capability and privacy checks for native APNs support.

Read-only: inspects entitlements, project configuration and source text of the
iPhone/Watch apps and the jarvisd notification provider. Run from the JARVIS
repository root; .pi/smoke-test.sh runs it as one of its checks.
"""
from pathlib import Path
import plistlib
import re
import subprocess

for required in (
    'projects/operation-jarvis/jarvisd/jarvisd_core/scheduler/apns_registration.py',
    'projects/operation-jarvis/jarvis-app/JARVIS/JARVIS.entitlements',
    'projects/operation-jarvis/jarvis-app/JARVISWatch/JARVISWatch.entitlements',
    'projects/operation-jarvis/jarvis-app/JARVISKit/Sources/JARVISKit/ScheduledJobHistoryStore.swift',
    'projects/operation-jarvis/jarvis-app/JARVISWatch/WatchJobsModel.swift',
    'projects/operation-jarvis/jarvis-app/JARVISWatch/Views/WatchJobsView.swift',
    'projects/operation-jarvis/jarvis-app/JARVISTests/WatchJobsModelTests.swift',
):
    assert Path(required).is_file(), f'missing {required}'

root = Path('projects/operation-jarvis/jarvis-app')
iphone = plistlib.loads((root / 'JARVIS/JARVIS.entitlements').read_bytes())
watch = plistlib.loads((root / 'JARVISWatch/JARVISWatch.entitlements').read_bytes())
assert iphone == {'aps-environment': 'development'}
assert watch == {'aps-environment': 'development'}
watch_info = plistlib.loads((root / 'JARVISWatch/Info.plist').read_bytes())
assert watch_info.get('UIBackgroundModes') == ['audio']
for forbidden in ('remote-notification', 'fetch', 'processing'):
    assert forbidden not in watch_info.get('UIBackgroundModes', [])
project = (root / 'project.yml').read_text(encoding='utf-8')
assert project.count('CODE_SIGN_ENTITLEMENTS:') == 2
assert 'JARVIS/JARVIS.entitlements' in project
assert 'JARVISWatch/JARVISWatch.entitlements' in project
settings = (root / 'JARVIS/Views/SettingsView.swift').read_text(encoding='utf-8')
assert 'DeveloperSigningSettingsView' not in settings
assert 'Developer Signing' not in settings
transport = (root / 'JARVIS/PushRegistrationSSHTransport.swift').read_text(encoding='utf-8')
command = '/Users/dylanrapanan/JARVIS/.venv/bin/python /Users/dylanrapanan/JARVIS/projects/operation-jarvis/jarvisd/jarvisd_core/scheduler/apns_registration.py'
assert command in transport
provider = Path('projects/operation-jarvis/jarvisd/jarvisd_core/scheduler/apns_provider.py').read_text(encoding='utf-8')
assert 'com.operation-jarvis.jarvis"' in provider
assert 'com.operation-jarvis.jarvis.watchkitapp"' in provider
assert 'MAX_ALERT_PREVIEW_CHARACTERS = 140' in provider
assert 'MAX_SESSION_NOTIFICATION_TITLE_CHARACTERS = 24' in provider
assert 'MAX_SESSION_NOTIFICATION_BODY_CHARACTERS = 60' in provider
assert 'SENSITIVE_CONTEXT_RE' in provider
assert 'FALLBACK_ALERT_BODY' in provider
iphone_copy = (root / 'JARVIS/Views/SettingsDetailView.swift').read_text(encoding='utf-8')
watch_copy = (root / 'JARVISWatch/Views/WatchConnectView.swift').read_text(encoding='utf-8')
assert 'Show Previews' in iphone_copy
assert 'Show Previews' in watch_copy
runner = Path('projects/operation-jarvis/jarvisd/jarvisd_core/scheduler/runner.py').read_text(encoding='utf-8')
assert 'DELETE FROM notification_devices' in runner
assert '_set_config_value(conn, "apns_dispatch_enabled", "0")' in runner
coordinator = (root / 'JARVIS/PushNotificationCoordinator.swift').read_text(encoding='utf-8')
watch_coordinator = (root / 'JARVISWatch/WatchPushNotificationCoordinator.swift').read_text(encoding='utf-8')
assert 'canRetrySecureUpdate' in coordinator
for source in (coordinator, watch_coordinator):
    assert '@Published private(set) var pendingRoute: ScheduledJobNavigationRequest?' in source
    assert 'if pendingRoute?.resultSequence == resultSequence { return }' in source
    assert 'response.actionIdentifier == UNNotificationDefaultActionIdentifier' in source
for retired in ('pendingResultSequence', 'consumePendingResultSequence', 'jarvisPushRoute', 'jarvisWatchPushRoute'):
    assert retired not in coordinator
    assert retired not in watch_coordinator
watch_dashboard = (root / 'JARVISWatch/Views/WatchDashboardContent.swift').read_text(encoding='utf-8')
watch_pages = (root / 'JARVISKit/Sources/JARVISKit/WatchDashboardPage.swift').read_text(encoding='utf-8')
assert 'public enum WatchDashboardPage:' in watch_pages
# APNs requires these destinations, not a particular unrelated page order.
# Pager membership/order/gestures are covered by WatchDashboardPageTests.swift.
page_cases = re.findall(r'^\s*case (\w+)\s*$', watch_pages, re.MULTILINE)
assert page_cases.count('terminal') == 1 and page_cases.count('jobs') == 1, \
    'Canonical Watch pages must retain terminal and scheduled-job destinations'
assert '@State private var selectedPage: WatchDashboardPage' in watch_dashboard
assert 'selectedPage = .jobs' in watch_dashboard
watch_jobs = (root / 'JARVISWatch/Views/WatchJobsView.swift').read_text(encoding='utf-8')
assert 'ForEach(model.sections.categories)' in watch_jobs and 'threads: category.threads' in watch_jobs
assert 'Archived Jobs' in watch_jobs and 'threads: model.sections.archived' in watch_jobs
assert 'result.output' in watch_jobs and 'result.error' in watch_jobs
assert 'WatchJobResultSheet' not in watch_jobs and 'bounded(' not in watch_jobs
watch_model = (root / 'JARVISWatch/WatchJobsModel.swift').read_text(encoding='utf-8')
assert 'if establishesFullHistory, !readState.baselineEstablished' in watch_model
assert 'guard pageIsVisible, sceneIsInteractive' in watch_model
assert 'historyCursorKey' in watch_model
assert 'response.results.count == 1' in watch_model
assert 'limit: 1' in watch_model
history_store = (root / 'JARVISKit/Sources/JARVISKit/ScheduledJobHistoryStore.swift').read_text(encoding='utf-8')
assert 'public static let limit = 100' in history_store
assert 'public static let maximumCatchUpPages = 5' in history_store
assert 'preserving sequence: Int' in history_store
assert 'completeFileProtectionUntilFirstUserAuthentication' in history_store
assert '.posixPermissions: 0o600' in history_store
tracked = subprocess.check_output(['git', 'ls-files'], text=True).splitlines()
assert not any(path.endswith('.p8') or Path(path).name.startswith('AuthKey_') for path in tracked)
print('native APNs capability and privacy assertions passed')
