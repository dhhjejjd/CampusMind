from pathlib import Path
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent.parent

manifest_path = root / 'android/AndroidManifest.xml'
manifest_text = manifest_path.read_text('utf8')
manifest_xml = ET.fromstring(manifest_text)
ns = '{http://schemas.android.com/apk/res/android}'
assert manifest_xml.attrib.get(f'{ns}versionCode') == '13', 'versionCode must be 13'
assert manifest_xml.attrib.get(f'{ns}versionName') == '0.13', 'versionName must be 0.13'

sdk = manifest_xml.find('uses-sdk')
assert sdk is not None
assert sdk.attrib.get(f'{ns}minSdkVersion') == '26'
assert sdk.attrib.get(f'{ns}targetSdkVersion') == '34'

app = manifest_xml.find('application')
assert app is not None
assert app.attrib.get(f'{ns}allowBackup') == 'false'
assert app.attrib.get(f'{ns}networkSecurityConfig') == '@xml/network'

net_xml = ET.fromstring((root / 'android/res/xml/network.xml').read_text('utf8'))
base_cfg = net_xml.find('base-config')
assert base_cfg is not None and base_cfg.attrib.get('cleartextTrafficPermitted') == 'false'
domains = {d.text.strip() for d in net_xml.findall('.//domain') if d.text}
assert domains <= {'127.0.0.1', '10.0.2.2'}, f'unexpected cleartext domains: {domains}'

plan_src = (root / 'android/src/PlanPage.java').read_text('utf8')
assert 'journeyHint' in plan_src
assert '我的计划' in plan_src or '计划' in plan_src

plan_api_src = (root / 'android/src/PlanApi.java').read_text('utf8')
assert 'preserve' in plan_api_src and 'revision' in plan_api_src

main_src = (root / 'android/src/Main.java').read_text('utf8')
assert 'CampusProfile.load(this)' in main_src

profile_src = (root / 'android/src/CampusProfile.java').read_text('utf8')
assert '示范校园' in profile_src and 'venueAliases' in profile_src

readme_text = (root / 'android/README.md').read_text('utf8')
assert 'Android 0.13' in readme_text, 'android/README.md version header must match Manifest 0.13'

print('PASS Android exposes journey handoff and plan status hooks (v0.13 manifest, network security, profile & preserve contracts verified)')
