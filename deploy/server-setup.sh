#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu 24.04 server. Run:  sudo bash server-setup.sh
# Installs Docker, turns on the firewall and automatic security updates, adds swap, sets India time.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
  echo "Please run with sudo:  sudo bash server-setup.sh"
  exit 1
fi
export DEBIAN_FRONTEND=noninteractive
USER_NAME="${SUDO_USER:-ubuntu}"

echo "==> India time (logs and backups are stamped in IST)"
timedatectl set-timezone Asia/Kolkata

echo "==> System updates"
apt-get update -y
apt-get upgrade -y
apt-get install -y ca-certificates curl openssl unattended-upgrades

# Oracle Cloud's Ubuntu image ships its own firewall (iptables rules saved in rules.v4) that rejects
# everything except SSH. Keep it, open the website ports above its final REJECT, and skip ufw, which
# would clash with it. Done before Docker starts so Docker's own rules never get saved into the file.
ORACLE_RULES=/etc/iptables/rules.v4
ORACLE=0
if [ -f "$ORACLE_RULES" ] && grep -q -- '^-A INPUT -j REJECT' "$ORACLE_RULES"; then
  ORACLE=1
  echo "==> Firewall (Oracle Cloud): opening the website ports"
  if ! grep -q -- '^-A INPUT -p tcp -m state --state NEW -m tcp --dport 443 -j ACCEPT' "$ORACLE_RULES"; then
    sed -i '/^-A INPUT -j REJECT/i \
-A INPUT -p tcp -m state --state NEW -m tcp --dport 80 -j ACCEPT\
-A INPUT -p tcp -m state --state NEW -m tcp --dport 443 -j ACCEPT\
-A INPUT -p udp -m udp --dport 443 -j ACCEPT' "$ORACLE_RULES"
    iptables-restore < "$ORACLE_RULES"
    # Reloading the rules drops Docker's; on a re-run, restarting Docker puts them back.
    if systemctl is-active --quiet docker; then systemctl restart docker; fi
  fi
fi

echo "==> Docker"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
usermod -aG docker "$USER_NAME"
systemctl enable --now docker

echo "==> Swap (lets a 1 GB server build the app without running out of memory)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if [ "$ORACLE" -eq 0 ]; then
  echo "==> Firewall: only SSH and the website"
  apt-get install -y ufw
  ufw allow OpenSSH
  ufw allow 80/tcp
  ufw allow 443/tcp
  ufw allow 443/udp
  ufw --force enable
fi

echo "==> Security updates install themselves"
dpkg-reconfigure -f noninteractive unattended-upgrades

echo
echo "Done. Type 'exit', then connect again so you can use docker without sudo."
