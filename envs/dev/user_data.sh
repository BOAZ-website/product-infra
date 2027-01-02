#!/bin/sh
# First-boot setup for the dev server (#379). Runs once as root through cloud-init.
# - Plain sh only: Lightsail may put its own script in front, so line 1 may not choose the shell.
# - ASCII only, no secrets. Anyone with access to the server can read this file.
# - Log: /var/log/cloud-init-output.log / Result: cloud-init status --long

# Stop at the first failure (cloud-init then reports "error"). Print each command to the log.
set -ex

# Never wait for keyboard input, and do not restart services in the middle of this script.
export DEBIAN_FRONTEND=noninteractive
export NEEDRESTART_MODE=l

# 1. Swap 2GB. The fstab line turns it on again after a reboot.
if ! grep -q '^/swapfile ' /etc/fstab; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 2. Container log limit: 10MB x 3 files per container. Written before Docker starts for the first time.
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  }
}
EOF

# 3. Packages. Ubuntu's own apt job can run right after boot and hold the lock, so retry for about 5 minutes.
retry() {
  n=0
  until "$@"; do
    n=$((n + 1))
    [ "$n" -lt 30 ] || { echo "gave up after $n tries: $*"; exit 1; }
    sleep 10
  done
}
retry apt-get -o APT::Update::Error-Mode=any update
retry apt-get -o DPkg::Lock::Timeout=300 install -y docker.io docker-compose-v2 git unattended-upgrades

# 4. Automatic security updates, once a day. The server does not reboot by itself.
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF

# 5. Check the result. Any failure here also shows up in cloud-init status.
swapon --show=NAME --noheadings | grep -qx /swapfile
systemctl is-enabled docker unattended-upgrades apt-daily.timer apt-daily-upgrade.timer
systemctl is-active docker
docker compose version
git --version
echo "dev server setup finished"
