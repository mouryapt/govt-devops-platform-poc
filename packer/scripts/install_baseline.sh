#!/bin/bash
set -euo pipefail

echo "=== Installing baseline packages ==="
apt-get update -qq
apt-get install -y --no-install-recommends \
  curl wget gnupg2 ca-certificates \
  apt-transport-https software-properties-common \
  python3 python3-pip \
  auditd audispd-plugins \
  aide \
  fail2ban \
  ufw \
  unattended-upgrades \
  logrotate \
  ntp \
  rsyslog

echo "=== Installing Puppet agent ==="
PUPPET_MAJOR=${PUPPET_VERSION:-8}
wget -q "https://apt.puppet.com/puppet${PUPPET_MAJOR}-release-jammy.deb" -O /tmp/puppet.deb
dpkg -i /tmp/puppet.deb
apt-get update -qq
apt-get install -y puppet-agent
rm -f /tmp/puppet.deb

echo "=== Configuring Puppet agent ==="
cat > /etc/puppetlabs/puppet/puppet.conf <<EOF
[main]
server = puppet.${PROJECT:-govt-platform}.internal
environment = production
runinterval = 30m
EOF

echo "=== Installing AWS SSM agent ==="
snap install amazon-ssm-agent --classic || true

echo "=== Configuring unattended-upgrades ==="
cat > /etc/apt/apt.conf.d/20auto-upgrades <<EOF
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOF

echo "=== Baseline installation complete ==="
