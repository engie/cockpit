# Tailscale Integration: tsnet vs Tailscale Serve

## Overview

There are two approaches for integrating Cockpit with Tailscale:

1. **Using Tailscale Serve** - Traditional reverse proxy approach
2. **Using tsnet** - Proxy becomes a Tailscale node itself ✨ **Recommended**

## Comparison

| Feature | Tailscale Serve | tsnet Proxy |
|---------|----------------|-------------|
| Setup complexity | Medium | **Easy** ✅ |
| Configuration required | Tailscale Serve config | Just start the service |
| Node count | +0 | +1 (proxy is a node) |
| Authentication source | Headers from Serve | **Direct from Tailscale API** ✅ |
| Identity verification | Trust headers | **Cryptographically verified** ✅ |
| Dependencies | Tailscale CLI | Just the proxy binary |
| Updates | Update Serve config | Update proxy binary |
| Flexibility | Limited to Serve features | **Full Tailscale API access** ✅ |

## Approach 1: Using Tailscale Serve (Original)

### Architecture
```
User → Tailscale Serve (adds headers) → Simple Proxy → Cockpit
```

### How it works
1. Tailscale Serve is configured to proxy to your local proxy
2. Tailscale Serve adds `Tailscale-User-Login` header
3. Simple reverse proxy converts to Authorization header
4. Cockpit authenticates user

### Setup
```bash
# Start the simple proxy
systemctl enable --now tailscale-cockpit-proxy

# Configure Tailscale Serve
tailscale serve https / http://127.0.0.1:9091
```

### Advantages
- ✅ Uses official Tailscale Serve feature
- ✅ Proxy is very simple
- ✅ No extra Tailscale node

### Disadvantages
- ❌ Requires Tailscale Serve configuration
- ❌ Trusts headers (less secure)
- ❌ Limited to Serve capabilities
- ❌ Can't customize auth logic easily

---

## Approach 2: Using tsnet (Recommended) ✨

### Architecture
```
User → tsnet Proxy (Tailscale node) → Cockpit
```

### How it works
1. The proxy **is a Tailscale node** on your tailnet
2. Users connect directly to the proxy's Tailscale hostname
3. Proxy uses `WhoIs` API to get **cryptographically verified** user identity
4. Proxy adds Authorization header
5. Cockpit authenticates user

### Setup
```bash
# Just start the service!
systemctl enable --now cockpit-tsnet-proxy

# On first start, authenticate the node
# (Will prompt for auth URL or use tskey)

# Access at: https://cockpit.your-tailnet.ts.net
```

**That's it!** No Tailscale Serve configuration needed.

### Advantages
- ✅ **Much simpler setup** - just one service to start
- ✅ **Cryptographically verified identity** - uses Tailscale WhoIs API
- ✅ **Direct Tailscale integration** - full API access
- ✅ **More secure** - no header spoofing possible
- ✅ **Flexible** - can add custom auth logic
- ✅ **No Serve config** - proxy handles everything
- ✅ **Better logging** - direct access to connection metadata
- ✅ **Custom hostname** - choose your own (e.g., `cockpit.your-tailnet.ts.net`)

### Disadvantages
- ❌ Adds one more node to your tailnet (the proxy itself)
- ❌ Slightly larger binary (includes Tailscale)

---

## Technical Deep Dive: tsnet Approach

### What is tsnet?

`tsnet` is a Go package that lets you embed Tailscale directly into your application. Your app becomes a Tailscale node that can:
- Listen for connections from the tailnet
- Authenticate connections using Tailscale's crypto
- Get user identity via WhoIs API
- Use all Tailscale features programmatically

### Authentication Flow

```
1. User connects to https://cockpit.your-tailnet.ts.net

2. Tailscale handles connection:
   - Validates user is on the tailnet
   - Establishes WireGuard tunnel
   - Provides connection metadata

3. Proxy calls WhoIs API:
   lc, _ := ts.LocalClient()
   whois, _ := lc.WhoIs(ctx, remoteAddr)

4. WhoIs returns verified identity:
   {
     "UserProfile": {
       "LoginName": "alice@example.com",
       "DisplayName": "Alice Smith",
       "ProfilePicURL": "..."
     },
     "Node": { ... },
     "Caps": [ ... ]
   }

5. Proxy creates Authorization header:
   Authorization: Tailscale-SSO <base64(alice@example.com)>

6. Request proxied to Cockpit with auth header

7. Cockpit auth command validates and logs in user
```

### Why WhoIs is More Secure

**Tailscale Serve (header-based):**
```
Header: Tailscale-User-Login: alice@example.com
```
- Just a string in an HTTP header
- Must trust that Serve added it
- Could theoretically be spoofed if proxy is misconfigured

**tsnet WhoIs API:**
```go
whois, err := lc.WhoIs(ctx, remoteAddr)
```
- Queries Tailscale control plane
- Returns cryptographically verified identity
- Based on WireGuard connection metadata
- **Cannot be spoofed** - backed by Tailscale's identity system

### Code Comparison

**Simple Proxy (Serve approach):**
```go
// Trust the header
tailscaleUser := req.Header.Get("Tailscale-User-Login")
if tailscaleUser != "" {
    encoded := base64.StdEncoding.EncodeToString([]byte(tailscaleUser))
    req.Header.Set("Authorization", "Tailscale-SSO " + encoded)
}
```

**tsnet Proxy:**
```go
// Get verified identity from Tailscale
lc, _ := ts.LocalClient()
whois, err := lc.WhoIs(r.Context(), r.RemoteAddr)
if err != nil {
    return http.StatusUnauthorized
}

// whois.UserProfile.LoginName is cryptographically verified
encoded := base64.StdEncoding.EncodeToString([]byte(whois.UserProfile.LoginName))
r.Header.Set("Authorization", "Tailscale-SSO " + encoded)
```

---

## Installation

### Installing tsnet Proxy

**From RPM:**
```bash
dnf install cockpit-auth-tailscale-tsnet
```

**From source:**
```bash
go get tailscale.com/tsnet
go build -o cockpit-tsnet-proxy cockpit-tsnet-proxy.go
sudo install -m 755 cockpit-tsnet-proxy /usr/libexec/
sudo install -m 644 systemd/cockpit-tsnet-proxy.service /etc/systemd/system/
```

### First-Time Setup

**Method 1: Interactive auth (easiest)**
```bash
# Start the service
sudo systemctl start cockpit-tsnet-proxy

# Check logs for auth URL
sudo journalctl -u cockpit-tsnet-proxy -f

# You'll see:
# To authenticate, visit: https://login.tailscale.com/a/...

# Visit the URL to authorize the node
# Service will automatically continue once authorized
```

**Method 2: Using an auth key**
```bash
# Generate an auth key at https://login.tailscale.com/admin/settings/keys

# Set it as an environment variable
sudo mkdir -p /etc/systemd/system/cockpit-tsnet-proxy.service.d/
cat <<EOF | sudo tee /etc/systemd/system/cockpit-tsnet-proxy.service.d/authkey.conf
[Service]
Environment="TS_AUTHKEY=tskey-auth-..."
EOF

# Start the service
sudo systemctl daemon-reload
sudo systemctl start cockpit-tsnet-proxy
```

**Method 3: Reusable auth key**
```bash
# For automated deployments, use a reusable key
# Generate at: https://login.tailscale.com/admin/settings/keys
# Check "Reusable" and optionally set expiration

# Set via environment
Environment="TS_AUTHKEY=tskey-auth-...-reusable"
```

### Customizing the Hostname

By default, the proxy uses hostname `cockpit`. You can customize:

```bash
sudo systemctl edit cockpit-tsnet-proxy

# Add:
[Service]
Environment="TS_HOSTNAME=my-cockpit-server"
```

Then access at: `https://my-cockpit-server.your-tailnet.ts.net`

### User Mapping

Same as the other methods:

```bash
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin"}'
EOF

systemctl daemon-reload
systemctl restart cockpit.socket
```

---

## Advanced Features with tsnet

### ACL-Based Authorization

You could extend the proxy to enforce Tailscale ACLs:

```go
whois, _ := lc.WhoIs(r.Context(), r.RemoteAddr)

// Check if user has specific capability
if !hasCapability(whois.Caps, "cockpit:admin") {
    http.Error(w, "Forbidden", http.StatusForbidden)
    return
}
```

### Group-Based Access

```go
// Only allow users from specific groups
allowedGroups := []string{"group:admins", "group:ops"}
userGroups := whois.UserProfile.Groups

if !hasAnyGroup(userGroups, allowedGroups) {
    http.Error(w, "Access denied", http.StatusForbidden)
    return
}
```

### Audit Logging

```go
log.Printf("Cockpit access: user=%s node=%s from=%s path=%s",
    whois.UserProfile.LoginName,
    whois.Node.Name,
    whois.Node.Hostinfo.IPAddresses,
    r.URL.Path)
```

### Tagged Node Support

```go
// Allow tagged devices (for automation)
if strings.HasPrefix(whois.Node.Name, "tag:automation") {
    // Use service account mapping
    req.Header.Set("X-Service-Account", "true")
}
```

---

## Migration from Tailscale Serve

If you're currently using Tailscale Serve:

```bash
# 1. Stop and disable Tailscale Serve
tailscale serve reset

# 2. Stop the old proxy
systemctl stop tailscale-cockpit-proxy
systemctl disable tailscale-cockpit-proxy

# 3. Install and start tsnet proxy
dnf install cockpit-auth-tailscale-tsnet
systemctl enable --now cockpit-tsnet-proxy

# 4. Authorize the new node (one-time)
# Check logs for auth URL

# 5. Update your bookmarks
# Old: https://yourhost.your-tailnet.ts.net
# New: https://cockpit.your-tailnet.ts.net
```

---

## Troubleshooting

### Node not appearing in tailnet

```bash
# Check service status
systemctl status cockpit-tsnet-proxy

# Check logs
journalctl -u cockpit-tsnet-proxy -n 50

# Common issues:
# - Need to authorize (check logs for URL)
# - Auth key expired
# - State directory permissions
```

### Authentication failing

```bash
# Enable verbose logging
systemctl edit cockpit-tsnet-proxy

[Service]
Environment="VERBOSE=1"

# Restart and check logs
systemctl restart cockpit-tsnet-proxy
journalctl -u cockpit-tsnet-proxy -f
```

### Port conflicts

```bash
# If port 443 is in use, use a different port
systemctl edit cockpit-tsnet-proxy

[Service]
Environment="HTTP_PORT=8443"

# Access at: https://cockpit.your-tailnet.ts.net:8443
```

---

## Recommendation

**Use tsnet for new installations** ✨

It's:
- Simpler to set up (one service vs two + configuration)
- More secure (cryptographic verification vs header trust)
- More flexible (full API access)
- Easier to maintain (one binary to update)

The only reason to use Tailscale Serve approach is if:
- You don't want an extra node in your tailnet
- You're already using Tailscale Serve for other services
- You want to minimize dependencies

---

## See Also

- [tsnet documentation](https://pkg.go.dev/tailscale.com/tsnet)
- [Tailscale WhoIs API](https://tailscale.com/kb/1080/cli#whois)
- [Tailscale authentication keys](https://tailscale.com/kb/1085/auth-keys)
- [Setup Guide](./SETUP.md)
