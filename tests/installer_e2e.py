"""Dedicated Linux test host only; installs an isolated native systemd Agent.
Requires release assets at /tmp/fc-pass-oss and installer in that tree.
Never overwrites the normal fc-pass-agent service or its state.
"""
import functools,http.server,json,os,pathlib,secrets,shlex,ssl,subprocess,threading,time,urllib.error
os.environ.setdefault('FC_PASS_E2E_BASE','http://127.0.0.1:18080/api/v1/')
from e2e import api,wait
PANEL=os.environ['FC_PASS_E2E_BASE'].removesuffix('/api/v1/').rstrip('/')

SERVICE='fc-pass-agent-installtest'
BASE='https://127.0.0.1:10443/fc-pass'
ASSETS=pathlib.Path(os.environ.get('FC_PASS_INSTALL_ASSETS','/tmp/fc-pass-oss'))
SCRIPT=ASSETS/'fc-pass/install-agent.sh'
ROOT=pathlib.Path('/etc')/SERVICE
BIN=pathlib.Path('/opt')/SERVICE/'bin/fc-pass-agent'
STATE=pathlib.Path('/var/lib')/SERVICE/'state.db'
CA='/etc/fc-pass/tls/server.crt'
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*args):pass
def command(*args,ok=True):
 p=subprocess.run(['bash',str(SCRIPT),'--service-name',SERVICE,*args],capture_output=True,text=True,timeout=180,env={**os.environ,'CURL_CA_BUNDLE':CA})
 if ok and p.returncode:raise AssertionError('installer failed: '+p.stdout+p.stderr)
 if not ok and not p.returncode:raise AssertionError('invalid installation unexpectedly succeeded')
 return p
def main():
 assert not list(ASSETS.rglob('SHA256SUMS')) and not list(ASSETS.rglob('*.sha256')), 'fixture should contain no checksum artifacts'
 api('login',json.loads(pathlib.Path('/root/fc-pass-shop-e2e-access.json').read_text()),'POST')
 original=api('admin/settings')['settings'];node=0
 primary_pid=subprocess.check_output(['systemctl','show','fc-pass-agent','-p','MainPID','--value'],text=True).strip()
 assert not ROOT.exists() and not STATE.parent.exists() and not BIN.parent.parent.exists(),'isolated test paths already exist; inspect instead of overwriting'
 handler=functools.partial(Quiet,directory=str(ASSETS));server=http.server.ThreadingHTTPServer(('127.0.0.1',10443),handler)
 tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(CA,'/etc/fc-pass/tls/server.key');server.socket=tls.wrap_socket(server.socket,server_side=True);threading.Thread(target=server.serve_forever,daemon=True).start()
 try:
  cfg={**original,'panel_url':PANEL,'agent_host':'127.0.0.1','agent_port':19443,'agent_transport':'plain','installer_url':BASE+'/install-agent.sh','release_base_url':BASE+'/releases','agent_version':os.environ.get('FC_PASS_INSTALL_VERSION','v0.11.0')}
  api('admin/settings',cfg,'PUT')
  created=api('admin/nodes',{'name':'installer-e2e-'+secrets.token_hex(4)},'POST');node=created['id']
  generated=api('admin/nodes/'+str(node)+'/install-command',{},'POST')
  assert generated['command'].startswith('wget ') and created['token'] in generated['command']
  assert '--panel-url' not in generated['command']
  # Download failures must not leave a partial installation.
  bad=command('--server','http://127.0.0.1:19443','--token',created['token'],'--binary-url',BASE+'/missing-binary',ok=False)
  assert not ROOT.exists()
  # Exercise the panel's download wrapper too. The local artifact
  # fixture uses the test CA; a public OSS endpoint uses the system trust store.
  wrapper=generated['command'].replace('wget ', 'wget --ca-certificate='+CA+' ',1).replace('bash fc-pass-install-agent.sh ', 'bash fc-pass-install-agent.sh --service-name '+SERVICE+' ',1)
  installed=subprocess.run(['bash','-c',wrapper],env={**os.environ,'CURL_CA_BUNDLE':CA},capture_output=True,text=True,timeout=180)
  assert installed.returncode==0, installed.stdout+installed.stderr
  info=lambda:next(n for n in api('admin/nodes') if n['id']==node)
  wait(lambda:info()['online'] and info()['applied_revision']>0)
  assert info()['token']==created['token']
  assert STATE.exists() and (ROOT/'agent.env').stat().st_mode&0o777==0o600
  original_env=(ROOT/'agent.env').read_bytes();old_binary=BIN.read_bytes()
  assert 'FC_PASS_PANEL_URL=' not in original_env.decode()
  assert subprocess.check_output([str(BIN),'-version'],text=True).startswith('fc-pass-agent '+cfg['agent_version']+' linux/amd64')
  print('PASS download without checksum files, persistent node key, enrollment and isolated systemd start',flush=True)
  new=api('admin/nodes/'+str(node)+'/install-command',{},'POST')
  upgrade=shlex.split(new['command'].split(' && bash fc-pass-install-agent.sh ',1)[1])
  assert new['existing_node']
  command(*upgrade)
  wait(lambda:info()['online'] and not info()['sync_error'])
  assert (ROOT/'agent.env').read_bytes()==original_env
  assert subprocess.check_output(['systemctl','show','fc-pass-agent','-p','MainPID','--value'],text=True).strip()==primary_pid
  assert '--upgrade' not in upgrade
  command('--server','http://127.0.0.1:19443','--token','a'*64,'--download-base',BASE+'/releases','--version',cfg['agent_version'],'--no-start')
  assert 'FC_PASS_NODE_TOKEN='+'a'*64 in (ROOT/'agent.env').read_text()
  assert list(STATE.parent.glob('state.db.before-reconfigure-*'))
  command(*upgrade)
  wait(lambda:info()['online'] and not info()['sync_error'])
  assert (ROOT/'agent.env').read_bytes()==original_env
  assert subprocess.check_output(['systemctl','show','fc-pass-agent','-p','MainPID','--value'],text=True).strip()==primary_pid
  print('PASS repeated installation preserves state, configuration overrides and rebuilt enrollment; primary Agent untouched',flush=True)
 finally:
  if node:
   n=next(n for n in api('admin/nodes') if n['id']==node)
   from plans_e2e import NODE_FIELDS
   cfg={k:n[k] for k in NODE_FIELDS};cfg['enabled']=False
   api('admin/nodes/'+str(node),cfg,'PUT')
   if STATE.exists():wait(lambda:next(n for n in api('admin/nodes') if n['id']==node)['applied_revision']>=next(n for n in api('admin/nodes') if n['id']==node)['config_revision'])
  subprocess.run(['systemctl','disable','--now',SERVICE],capture_output=True)
  subprocess.run(['systemctl','disable','--now',SERVICE+'-update.path'],capture_output=True)
  subprocess.run(['systemctl','stop',SERVICE+'-update.service'],capture_output=True)
  if node:api('admin/nodes/'+str(node),{},'DELETE')
  api('admin/settings',original,'PUT');server.shutdown()
  # Exact isolated fixture directories only; never remove the production state.
  import shutil
  for p in [ROOT,STATE.parent,BIN.parent.parent]:
   assert p.name==SERVICE and SERVICE!='fc-pass-agent'
   if p.exists():shutil.rmtree(p)
  pathlib.Path('/etc/systemd/system/'+SERVICE+'.service').unlink(missing_ok=True)
  for suffix in ['-update.path','-update.service']:pathlib.Path('/etc/systemd/system/'+SERVICE+suffix).unlink(missing_ok=True)
  subprocess.run(['systemctl','daemon-reload'],check=True)
 print('ALL INSTALLER E2E TESTS PASSED',flush=True)
if __name__=='__main__':main()
