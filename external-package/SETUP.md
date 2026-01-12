# Tailscale SSO Setup Guide

This guide covers multiple deployment options for cockpit-auth-tailscale as a standalone package.

## Deployment Options

### Option 1: Using the Tailscale-Cockpit Proxy (Recommended)

This is the **cleanest solution for a standalone package** - no cockpit-ws modifications needed.

**Architecture:**
```
Tailscale Serve → tailscale-cockpit-proxy (port 9091) → cockpit-ws (port 9090)
```

**Setup:**

1. **Install the package:**
   ```bash
   dnf install cockpit-auth-tailscale
   ```

2. **Enable and start the proxy:**
   ```bash
   systemctl enable --now tailscale-cockpit-proxy
   ```

3. **Configure Tailscale Serve to use the proxy:**
   ```bash
   # Point to the proxy port instead of cockpit directly
   tailscale serve https / http://127.0.0.1:9091
   ```

4. **Configure user mapping:**
   ```bash
   # Create systemd override for cockpit-ws
   mkdir -p /etc/systemd/system/cockpit.service.d/
   cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
   [Service]
   Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin","bob@example.com":"bob"}'
   EOF

   systemctl daemon-reload
   systemctl restart cockpit.socket
   ```

5. **Test:**
   - Access Cockpit through your Tailscale URL
   - You should be automatically logged in
   - Check logs: `journalctl -u tailscale-cockpit-proxy -f`

**Advantages:**
- ✅ No cockpit-ws modifications required
- ✅ Clean separation of concerns
- ✅ Easy to debug (separate service)
- ✅ Can be packaged independently

**Disadvantages:**
- ❌ Additional service to manage
- ❌ Slight overhead from proxy layer

---

### Option 2: With cockpit-ws Patch (Most Integrated)

If you can patch cockpit-ws (or get the patch upstreamed), this is the most elegant solution.

**Setup:**

1. **Apply patch to cockpit-ws:**
   ```bash
   cd /path/to/cockpit-source
   patch -p1 < /usr/share/cockpit-auth-tailscale/patches/001-tailscale-header.patch
   make && make install
   ```

2. **Configure Tailscale Serve directly:**
   ```bash
   tailscale serve https / http://127.0.0.1:9090
   ```

3. **Configure user mapping** (same as Option 1, step 4)

**Advantages:**
- ✅ Most efficient (no proxy)
- ✅ Simpler architecture
- ✅ Direct integration

**Disadvantages:**
- ❌ Requires patching cockpit-ws
- ❌ Patch needs maintenance across versions

**Upstreaming:**
The patch is minimal and generic (adds support for custom auth headers). Consider submitting to upstream Cockpit:
- https://github.com/cockpit-project/cockpit

---

### Option 3: Using nginx/HAProxy

If you already have nginx or HAProxy, you can use it instead of the Go proxy.

**nginx with Lua** (`/etc/nginx/conf.d/cockpit-tailscale.conf`):

```nginx
server {
    listen 127.0.0.1:9091;

    location / {
        set $auth_header "";
        set_by_lua_block $auth_header {
            local user = ngx.var.http_tailscale_user_login
            if user then
                local base64 = require("ngx.base64")
                return "Tailscale-SSO " .. base64.encode(user)
            end
            return ""
        }

        proxy_set_header Authorization $auth_header;
        proxy_pass http://127.0.0.1:9090;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

**HAProxy** (`/etc/haproxy/haproxy.cfg`):

```
frontend tailscale_frontend
    bind 127.0.0.1:9091
    mode http
    default_backend cockpit_backend

backend cockpit_backend
    mode http
    server cockpit 127.0.0.1:9090

    # Convert Tailscale header to Authorization
    http-request set-var(txn.ts_user) req.hdr(Tailscale-User-Login)
    http-request set-header Authorization "Tailscale-SSO %[var(txn.ts_user),base64]" if { var(txn.ts_user) -m found }
```

Then configure Tailscale Serve to use port 9091.

---

## User Mapping Configuration

The auth command supports multiple mapping strategies:

### Strategy 1: Automatic (email → username)

No configuration needed. Extracts username from email:
- `alice@example.com` → `alice`
- `bob@company.org` → `bob`

### Strategy 2: JSON Mapping (Recommended)

Map specific users via environment variable:

```bash
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin","bob@example.com":"bob","charlie@company.org":"charlie"}'
EOF

systemctl daemon-reload
systemctl restart cockpit.socket
```

### Strategy 3: Per-User Environment Variables

For a small number of users:

```bash
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment="COCKPIT_TAILSCALE_USER_MAP_ALICE_AT_EXAMPLE_COM=admin"
Environment="COCKPIT_TAILSCALE_USER_MAP_BOB_AT_EXAMPLE_COM=bob"
EOF

systemctl daemon-reload
systemctl restart cockpit.socket
```

---

## Security Configuration

### 1. Ensure localhost-only binding

Cockpit should only listen on localhost:

```bash
# Check cockpit socket configuration
systemctl cat cockpit.socket

# Should show:
# ListenStream=127.0.0.1:9090
```

If it's `0.0.0.0:9090`, edit `/etc/systemd/system/cockpit.socket.d/listen.conf`:

```ini
[Socket]
ListenStream=
ListenStream=127.0.0.1:9090
```

Then reload:
```bash
systemctl daemon-reload
systemctl restart cockpit.socket
```

### 2. Configure firewall

Block external access:

```bash
# Remove cockpit from firewall
firewall-cmd --permanent --remove-service=cockpit
firewall-cmd --reload
```

### 3. Disable other auth methods (optional)

Edit `/etc/cockpit/conf.d/50-tailscale-sso.conf`:

```ini
[tailscale-sso]
command = /usr/libexec/cockpit-auth-tailscale
timeout = 30

# Disable password authentication
[basic]
action = none

[negotiate]
action = none
```

---

## Troubleshooting

### Check if Tailscale headers are being received

**With the proxy:**
```bash
journalctl -u tailscale-cockpit-proxy -f
```

Look for: `Tailscale user detected: user@example.com`

**Without the proxy (direct):**
```bash
journalctl -u cockpit-ws -f
```

### Test the auth command directly

```bash
# Simulate authentication
cat <<EOF | /usr/libexec/cockpit-auth-tailscale localhost
32

{"command":"authorize","challenge":"*","cookie":"test"}
EOF
```

### Verify user mapping

```bash
# Test with environment variables
export COCKPIT_TAILSCALE_USER_MAP='{"alice@example.com":"admin"}'

# Run auth command
echo -e '71\n\n{"command":"authorize","challenge":"*","cookie":"test","response":"Tailscale-SSO YWxpY2VAZXhhbXBsZS5jb20="}' | \
  /usr/libexec/cockpit-auth-tailscale localhost
```

### Common Issues

**Issue:** "Cannot map Tailscale user to local system user"

**Solution:** Either:
1. Create a local user matching the email prefix: `useradd alice`
2. Configure explicit mapping (see User Mapping Configuration above)

**Issue:** Authentication not triggered

**Solution:** Verify:
1. Tailscale Serve is adding headers (check with `curl -v`)
2. Proxy/cockpit-ws is receiving headers (check logs)
3. `/etc/cockpit/conf.d/50-tailscale-sso.conf` exists and is valid

---

## Recommended Deployment

For a production standalone package, we recommend:

1. **Use Option 1** (tailscale-cockpit-proxy)
   - Cleanest separation
   - No core dependencies
   - Easy to debug

2. **Or work towards upstreaming** the small cockpit-ws patch
   - Then switch to Option 2
   - Most efficient long-term

---

## Building from Source

```bash
# Build the proxy
go build -o tailscale-cockpit-proxy tailscale-cockpit-proxy.go

# Install manually
sudo install -m 755 tailscale-cockpit-proxy /usr/libexec/
sudo install -m 755 cockpit-auth-tailscale /usr/libexec/
sudo install -m 644 conf.d/50-tailscale-sso.conf /etc/cockpit/conf.d/
sudo install -m 644 systemd/tailscale-cockpit-proxy.service /etc/systemd/system/
sudo systemctl daemon-reload
```

## Building RPM

```bash
# Create tarball
tar czf cockpit-auth-tailscale-1.0.0.tar.gz cockpit-auth-tailscale conf.d/ systemd/ *.md

# Build RPM
rpmbuild -ba cockpit-auth-tailscale.spec
```
