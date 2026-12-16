#!/usr/bin/env bash
# sshproxy.sh -- get a 24-hour Tiny Titan SSH certificate (modelled on NERSC's sshproxy.sh).
#
# A new ed25519 key pair is generated locally; only the PUBLIC key is sent, with
# your password + one-time password, over HTTPS to the portal. The portal's
# user CA signs it and the certificate is written next to the private key:
#
#     ~/.ssh/tinytitan            private key (never leaves this machine)
#     ~/.ssh/tinytitan-cert.pub   certificate, valid for 24 hours
#
# Then:  ssh -i ~/.ssh/tinytitan <user>@login01
#
# Usage: sshproxy.sh [-u user] [-o keyfile] [-U portal_url] [-c ca_cert] [-a] [-h]
set -euo pipefail

user="${USER:-$(id -un)}"
keyfile="$HOME/.ssh/tinytitan"
url="${TT_PORTAL_URL:-https://portal}"
cacert="${TT_CA_CERT:-}"
add_agent=0

usage() {
    cat <<EOF
Usage: $(basename "$0") [options]
  -u <user>      cluster username (default: $user)
  -o <file>      private key path (default: ~/.ssh/tinytitan); certificate is <file>-cert.pub
  -U <url>       portal base URL (default: $url, or \$TT_PORTAL_URL)
  -c <file>      CA certificate for the portal's HTTPS (default: system store, or \$TT_CA_CERT)
  -a             also add the key and certificate to ssh-agent (expires with the certificate)
  -h             show this help
You will be prompted for your password immediately followed by your 6-digit OTP
(password+OTP, as at NERSC). If you have not enrolled MFA, enter only your password.
EOF
}

while getopts ":u:o:U:c:ah" opt; do
    case "$opt" in
        u) user="$OPTARG" ;;
        o) keyfile="$OPTARG" ;;
        U) url="${OPTARG%/}" ;;
        c) cacert="$OPTARG" ;;
        a) add_agent=1 ;;
        h) usage; exit 0 ;;
        :) echo "Option -$OPTARG needs an argument" >&2; usage >&2; exit 2 ;;
        *) echo "Unknown option -$OPTARG" >&2; usage >&2; exit 2 ;;
    esac
done

if [[ ! "$user" =~ ^[a-z][a-z0-9_-]{1,31}$ ]]; then
    echo "Invalid username: $user" >&2; exit 2
fi
for tool in curl ssh-keygen; do
    command -v "$tool" >/dev/null || { echo "$tool is required" >&2; exit 1; }
done

curl_opts=(--silent --show-error --proto '=https' --tlsv1.2 --max-time 60)
if [[ "$url" == http://127.0.0.1* || "$url" == http://localhost* ]]; then
    curl_opts=(--silent --show-error --max-time 60)   # local development only
fi
[[ -n "$cacert" ]] && curl_opts+=(--cacert "$cacert")

read -r -s -p "Password+OTP for ${user}: " secret
echo
[[ -n "$secret" ]] || { echo "No password entered" >&2; exit 1; }

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT
chmod 700 "$tmpdir"
ssh-keygen -q -t ed25519 -N '' -C "${user}@tinytitan-sshproxy" -f "$tmpdir/key"

# Credentials go to curl on stdin as a config file, never on the command line
# (where other users could see them with ps).
esc_secret="${secret//\\/\\\\}"
esc_secret="${esc_secret//\"/\\\"}"
http_code=$(printf 'user = "%s:%s"\n' "$user" "$esc_secret" | \
    curl "${curl_opts[@]}" -K - -X POST -H 'Content-Type: text/plain' \
         --data-binary "@$tmpdir/key.pub" -o "$tmpdir/cert" -w '%{http_code}' \
         "$url/api/sshproxy") || { echo "Could not reach $url" >&2; exit 1; }
unset secret esc_secret

if [[ "$http_code" != 200 ]]; then
    echo "sshproxy failed (HTTP $http_code): $(head -c 300 "$tmpdir/cert" 2>/dev/null)" >&2
    exit 1
fi
if ! grep -q -- '-cert-v01@openssh.com ' "$tmpdir/cert"; then
    echo "Unexpected response from server" >&2; exit 1
fi

mkdir -p "$(dirname "$keyfile")"
chmod 700 "$(dirname "$keyfile")"
install -m 600 "$tmpdir/key" "$keyfile"
install -m 644 "$tmpdir/key.pub" "${keyfile}.pub"
install -m 644 "$tmpdir/cert" "${keyfile}-cert.pub"

echo "Successfully obtained ssh key $keyfile"
ssh-keygen -L -f "${keyfile}-cert.pub" | sed -n 's/^ *Valid: /Valid: /p'
if [[ "$add_agent" == 1 ]]; then
    ssh-add -t 86400 "$keyfile" && echo "Added to ssh-agent"
fi
echo "Log in with:  ssh -i $keyfile ${user}@login01"
