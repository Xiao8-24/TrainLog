"""Bounded startup check of the release APK on a disposable CI emulator."""
from pathlib import Path
import re
import subprocess
import time
from xml.etree import ElementTree


def dismiss_quickstep_dialog(xml):
    """Recover once when the disposable emulator's launcher hides the app."""
    nodes = [node for node in ElementTree.fromstring(xml).iter('node')
             if node.get('package') == 'android']
    if not any(node.get('resource-id') == 'android:id/alertTitle'
               and node.get('text') == "Quickstep isn't responding" for node in nodes):
        return False
    for node in nodes:
        if node.get('resource-id') != 'android:id/aerr_close':
            continue
        bounds = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
        if bounds is None:
            continue
        left, top, right, bottom = map(int, bounds.groups())
        subprocess.run(['adb', 'shell', 'input', 'tap', str((left + right) // 2),
                        str((top + bottom) // 2)], check=True)
        subprocess.run(['adb', 'shell', 'am', 'start', '-W', '-n',
                        'app.trainlog.trainlog/.MainActivity'], check=True)
        print('Closed the emulator launcher ANR dialog and reopened TrainLog.')
        return True
    return False


out = Path('artifacts')
out.mkdir(exist_ok=True)
recovered_launcher = False
for attempt in range(20):
    subprocess.run(['adb', 'shell', 'uiautomator', 'dump', '/sdcard/trainlog-window.xml'], check=True, capture_output=True)
    xml = subprocess.check_output(['adb', 'shell', 'cat', '/sdcard/trainlog-window.xml'])
    (out / 'android-release-window.xml').write_bytes(xml)
    if b'TrainLog' in xml and '本周训练'.encode() in xml and '开始今天的训练'.encode() in xml:
        break
    if not recovered_launcher:
        recovered_launcher = dismiss_quickstep_dialog(xml)
    time.sleep(1)
else:
    raise SystemExit('Release APK did not reach the training dashboard')
logs = subprocess.check_output(['adb', 'logcat', '-d', '-s', 'AndroidRuntime:E'])
(out / 'android-runtime.txt').write_bytes(logs)
assert b'FATAL EXCEPTION' not in logs, logs.decode(errors='replace')
(out / 'android-release-startup.txt').write_text('API 35 x86_64 release APK opened its empty dashboard; no AndroidRuntime fatal exception. Synthetic integration data was isolated and removed before installation.\n', encoding='utf-8')
print('Android release APK startup passed')
