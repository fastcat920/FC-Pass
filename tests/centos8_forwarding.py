"""Exercise login, node enrollment and TCP/UDP on the disposable CentOS VM."""
import http.cookiejar
import json
import pathlib
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.request

client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def api(path, data=None, method=None):
    request = urllib.request.Request('http://127.0.0.1:8080/api/v1/' + path,
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers={'Content-Type': 'application/json'}, method=method)
    with client.open(request, timeout=5) as response:
        return json.load(response)


def wait(check):
    for _ in range(120):
        value = check()
        if value:
            return value
        time.sleep(.25)
    raise RuntimeError('Timed out waiting for node configuration')


def round_trip(rule_path, node, protocol):
    kind = socket.SOCK_STREAM if protocol == 'tcp' else socket.SOCK_DGRAM
    with socket.socket(type=kind) as target:
        target.bind(('192.0.2.12', 0))
        if protocol == 'tcp':
            target.listen()

        def echo():
            if protocol == 'tcp':
                connection, _ = target.accept()
                with connection:
                    connection.sendall(connection.recv(64))
            else:
                data, address = target.recvfrom(64)
                target.sendto(data, address)

        threading.Thread(target=echo, daemon=True).start()
        rule = api(rule_path, {'node_id': node, 'protocol': protocol, 'enabled': True,
                               'targets': ['192.0.2.12:' + str(target.getsockname()[1])]})
        port = wait(lambda: next((r['listen_port'] for r in api(rule_path)
                                  if r['id'] == rule['id'] and r['status'] == 'active'), None))
        with socket.socket(type=kind) as test:
            test.settimeout(5)
            test.connect(('127.0.0.1', port))
            test.sendall(b'FC-Pass')
            assert test.recv(64) == b'FC-Pass'
        print('PASS', protocol, 'forwarding')


def main():
    password = re.search(r'管理员密码：([^\r\n]+)', pathlib.Path('/root/fc-pass-install-test.log').read_text())[1]
    api('login', {'username': 'admin', 'password': password})
    # Only the disposable VM's documentation subnet is used by this fixture.
    settings = api('admin/settings')['settings']
    settings['target_deny_cidrs'].remove('192.0.2.0/24')
    api('admin/settings', settings, 'PUT')
    subprocess.run(['ip', 'addr', 'replace', '192.0.2.12/32', 'dev', 'lo'], check=True)
    node = api('admin/nodes', {'name': 'centos-test', 'enabled': True, 'public_address': '127.0.0.1',
                               'listen_host': '127.0.0.1', 'port_min': 23000, 'port_max': 23999, 'allow_direct': True})
    token = pathlib.Path('/root/fc-pass-agent-test-token')
    token.write_text(node['token'])
    try:
        subprocess.run(['bash', 'install-agent.sh', '--server', 'http://127.0.0.1:9443',
                        '--token-file', str(token), '--version', 'v0.20.4'], check=True)
    finally:
        token.unlink()
    wait(lambda: any(n['id'] == node['id'] and n['online'] for n in api('admin/nodes')))
    group = api('admin/node-groups', {'name': 'test', 'enabled': True, 'node_ids': [node['id']]})['id']
    plan = api('admin/plans', {'name': 'test', 'enabled': True, 'max_rules': 10, 'max_connections': 100,
                               'quota_bytes': 1 << 30, 'speed_mbps': 100, 'duration_days': 30, 'node_group_ids': [group]})['id']
    user = api('admin/users', {'username': 'forwardtest', 'password': secrets.token_hex(16),
                               'enabled': True, 'plan_id': plan})['id']
    for protocol in ('tcp', 'udp'):
        round_trip('admin/users/' + str(user) + '/rules', node['id'], protocol)


if __name__ == '__main__':
    main()
