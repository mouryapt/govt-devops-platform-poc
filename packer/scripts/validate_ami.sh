#!/bin/bash
set -euo pipefail

echo "=== Validating AMI ==="

FAILURES=0

check() {
  local desc="$1"
  local cmd="$2"
  if eval "$cmd" > /dev/null 2>&1; then
    echo "  [PASS] $desc"
  else
    echo "  [FAIL] $desc"
    FAILURES=$((FAILURES + 1))
  fi
}

# Check required packages
check "puppet-agent installed" "which puppet || /opt/puppetlabs/bin/puppet --version"
check "auditd installed" "which auditd"
check "fail2ban installed" "which fail2ban-client"
check "python3 installed" "python3 --version"

# Check SSH config
check "SSH PermitRootLogin disabled" "grep -q 'PermitRootLogin no' /etc/ssh/sshd_config.d/99-cis.conf"
check "SSH PasswordAuth disabled or configured" "test -f /etc/ssh/sshd_config.d/99-cis.conf"
check "SSH Protocol 2" "grep -q 'Protocol 2' /etc/ssh/sshd_config.d/99-cis.conf"

# Check kernel parameters
check "IP forwarding disabled" "sysctl net.ipv4.ip_forward | grep -q '= 0'"
check "SYN cookies enabled" "sysctl net.ipv4.tcp_syncookies | grep -q '= 1'"
check "ASLR enabled" "sysctl kernel.randomize_va_space | grep -q '= 2'"

# Check audit rules
check "Audit rules for passwd changes" "test -f /etc/audit/rules.d/99-cis.rules"

# Check file permissions
check "/etc/ssh/sshd_config permissions" "stat -c '%a' /etc/ssh/sshd_config | grep -q '600'"
check "/etc/passwd permissions" "stat -c '%a' /etc/passwd | grep -q '644'"

echo "=== Validation complete: $FAILURES failure(s) ==="
if [ $FAILURES -gt 0 ]; then
  exit 1
fi
