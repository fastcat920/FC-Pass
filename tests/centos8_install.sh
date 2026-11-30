#!/usr/bin/env bash
# GitHub Ubuntu runner: use a disposable CentOS Linux VM with its own systemd and SELinux.
set -euo pipefail
work=$(mktemp -d)
trap 'if [[ -s "$work/qemu.pid" ]]; then kill "$(cat "$work/qemu.pid")" || true; fi; rm -rf -- "$work"' EXIT
image=CentOS-8-GenericCloud-8.4.2105-20210603.0.x86_64.qcow2
curl --retry 3 -fLsS "https://cloud.centos.org/centos/8/x86_64/images/$image" -o "$work/centos.img"
echo "3510fc7deb3e1939dbf3fe6f65a02ab1efcc763480bc352e4c06eca2e4f7c2a2  $work/centos.img" | sha256sum -c -
qemu-img resize "$work/centos.img" 12G
ssh-keygen -q -t ed25519 -N '' -f "$work/key"
cat > "$work/user-data" <<CLOUD
#cloud-config
users:
  - name: verify
    sudo: ALL=(ALL) NOPASSWD:ALL
    ssh_authorized_keys:
      - $(cat "$work/key.pub")
CLOUD
echo 'instance-id: fc-pass-centos8' > "$work/meta-data"
cloud-localds "$work/seed.iso" "$work/user-data" "$work/meta-data"
accel=tcg
if [[ -w /dev/kvm ]]; then accel=kvm; fi
qemu-system-x86_64 -accel "$accel" -smp 2 -m 2048 -display none -daemonize -pidfile "$work/qemu.pid" \
  -drive "file=$work/centos.img,if=virtio" -drive "file=$work/seed.iso,format=raw,if=virtio" \
  -netdev user,id=net,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=3 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$work/known_hosts" -i "$work/key")
remote=(ssh "${ssh_opts[@]}" -p 2222 verify@127.0.0.1)
for i in {1..120}; do "${remote[@]}" true 2>/dev/null && break; sleep 2; done
# Reuse a published panel binary (only the native installation scripts change).
curl -fLsS --retry 3 https://github.com/fastcat920/FC-Pass/releases/download/v0.20.4/fc-pass-panel-linux-amd64.tar.gz -o "$work/panel.tar.gz"
python3 - "$work/install-panel.sh" <<'PY'
from pathlib import Path
import sys
s=Path('scripts/install-panel.sh').read_text()
for name, file in [('manager','fc-passctl.sh'),('updater','fc-pass-update.py')]:
    marker='FC_PASS_'+name.upper()+'_PAYLOAD'
    payload=Path('scripts',file).read_text().rstrip()
    s=s.replace('# PACKAGED_'+name.upper(),f"write_{name}_payload() {{\ncat <<'{marker}'\n{payload}\n{marker}\n}}")
Path(sys.argv[1]).write_text(s)
PY
scp "${ssh_opts[@]}" -P 2222 "$work/panel.tar.gz" "$work/install-panel.sh" scripts/install-agent.sh scripts/fc-passctl.sh scripts/fc-pass-update.py tests/centos8_forwarding.py verify@127.0.0.1:
"${remote[@]}" 'sudo bash -se' <<'GUEST'
set -euo pipefail
umask 077
grep -F 'CentOS Linux' /etc/os-release
test "$(getenforce)" = Enforcing
bash install-panel.sh --check
# Bring up a real reverse proxy and active firewalld in this disposable guest.
repos=(--disablerepo='*')
for repo in BaseOS AppStream; do
  repos+=(--repofrompath="vm-$repo,https://archive.kernel.org/centos-vault/8.5.2111/$repo/x86_64/os" --enablerepo="vm-$repo"
          --setopt="vm-$repo.gpgcheck=1" --setopt="vm-$repo.gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-centosofficial")
done
dnf "${repos[@]}" -y install nginx firewalld
systemctl enable --now firewalld
install_panel() {
  bash install-panel.sh --host 127.0.0.1 --yes --firewall auto --package "$PWD/panel.tar.gz" "$@" > /root/fc-pass-install-test.log
}
install_panel
firewall-cmd --query-port=8080/tcp
firewall-cmd --query-port=9443/tcp
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost -addext 'subjectAltName=DNS:localhost' \
  -keyout /etc/pki/tls/private/fc-pass.key -out /etc/pki/tls/certs/fc-pass.crt
cat > /etc/nginx/conf.d/fc-pass.conf <<'NGINX'
server {
 listen 443 ssl;
 server_name localhost;
 ssl_certificate /etc/pki/tls/certs/fc-pass.crt;
 ssl_certificate_key /etc/pki/tls/private/fc-pass.key;
 location / { proxy_pass http://127.0.0.1:8080; proxy_set_header X-Forwarded-Proto https; }
}
NGINX
setsebool httpd_can_network_connect on
systemctl enable --now nginx
curl --cacert /etc/pki/tls/certs/fc-pass.crt -fsS https://localhost/healthz
python3 centos8_forwarding.py
/opt/fc-pass/bin/fc-pass-update --service fc-pass --check --version v0.20.4
curl -fsS http://127.0.0.1:8080/healthz
systemctl is-active fc-pass fc-pass-update.path postgresql-16
printf 'admin\n' | /usr/local/bin/fc-passctl panel reset-password >/root/fc-pass-reset-test.log
grep -q '新的管理员密码' /root/fc-pass-reset-test.log
bash install-panel.sh --check | grep '可复用'
# Second FC-Pass instance must reuse the running PostgreSQL service.
install_panel --service-name fc-pass-panel-test --http-port 18080 --grpc-port 19443 --skip-dependencies
sudo -u postgres /usr/pgsql-16/bin/psql -At -d fc-pass -c 'select count(*) from users where is_admin' | grep -x 1
systemctl restart fc-pass-panel-test
curl --retry 10 --retry-connrefused -fsS http://127.0.0.1:18080/healthz
GUEST
