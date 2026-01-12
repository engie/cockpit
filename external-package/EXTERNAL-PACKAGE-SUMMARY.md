# Creating cockpit-auth-tailscale as an External Package

## Summary

Yes! The Tailscale SSO functionality **can be packaged as a separate RPM** outside the core Cockpit repository. This document explains the complete approach.

## Package Structure

```
cockpit-auth-tailscale/
├── cockpit-auth-tailscale          # Auth command (Python)
├── cockpit-tsnet-proxy.go          # tsnet proxy (RECOMMENDED)
├── tailscale-cockpit-proxy.go      # Simple proxy (alternative)
├── conf.d/
│   └── 50-tailscale-sso.conf       # Cockpit configuration
├── systemd/
│   ├── cockpit-tsnet-proxy.service      # For tsnet method
│   └── tailscale-cockpit-proxy.service  # For Serve method
├── patches/
│   └── 001-tailscale-header-support.patch  # Optional cockpit-ws patch
├── cockpit-auth-tailscale.spec     # RPM spec (3 subpackages)
├── README.md                       # Overview
├── SETUP.md                        # Setup guide
└── TSNET-APPROACH.md               # tsnet detailed documentation
```

## Deployment Options

### Option 1: tsnet Proxy (✨ **RECOMMENDED**)

**Architecture:**
```
User → tsnet Proxy (Tailscale node) → cockpit-ws
```

**Advantages:**
- ✅ **Easiest setup** - Just start one service
- ✅ **Most secure** - Cryptographically verified identities via Tailscale WhoIs API
- ✅ **No Tailscale Serve config** - Proxy joins tailnet directly as a node
- ✅ **Zero cockpit-ws modifications**
- ✅ **Direct Tailscale integration** - Full API access
- ✅ **Better logging** - Direct access to connection metadata

**What's in the package:**
- `cockpit-auth-tailscale` - Python auth command
- `cockpit-tsnet-proxy` - tsnet-based proxy
- Systemd service for the proxy
- Configuration files

**User installation:**
```bash
dnf install cockpit-auth-tailscale-tsnet
systemctl enable --now cockpit-tsnet-proxy
# On first start, authorize the node (check logs for URL)
# Access at: https://cockpit.your-tailnet.ts.net
```

**This is the best option for a standalone package.**

**Why tsnet is better:**
- Proxy becomes a Tailscale node with its own identity
- User identity is obtained directly from Tailscale control plane
- No intermediary (Tailscale Serve) needed
- Cannot be spoofed - backed by WireGuard crypto
- See [TSNET-APPROACH.md](./TSNET-APPROACH.md) for detailed comparison

---

### Option 2: Simple Proxy with Tailscale Serve

**Architecture:**
```
User → Tailscale Serve → tailscale-cockpit-proxy → cockpit-ws
```

**Advantages:**
- ✅ **Zero cockpit-ws modifications**
- ✅ Clean, modular design
- ✅ Simple reverse proxy

**User installation:**
```bash
dnf install cockpit-auth-tailscale-proxy
systemctl enable --now tailscale-cockpit-proxy
tailscale serve https / http://127.0.0.1:9091
```

**Use this if:**
- You don't want an extra node in your tailnet
- You're already using Tailscale Serve for other services

---

### Option 3: With Optional Patch

**Architecture:**
```
Tailscale Serve → cockpit-ws (patched)
```

**What's in the package:**
- `cockpit-auth-tailscale` - Python auth command
- `001-tailscale-header-support.patch` - 30-line patch for cockpit-ws
- Configuration files

**User has two choices:**

**A. Use without patching** (with proxy):
```bash
dnf install cockpit-auth-tailscale-proxy
# Use the proxy as in Option 1
```

**B. Apply patch to cockpit-ws** (more integrated):
```bash
dnf install cockpit-auth-tailscale
cd /path/to/cockpit-source
patch -p1 < /usr/share/doc/cockpit-auth-tailscale/patches/001-tailscale-header-support.patch
# Rebuild cockpit
```

**Advantages:**
- ✅ Flexibility - works with or without patching
- ✅ Patch is small and could be upstreamed
- ✅ Clean package even without the patch

---

### Option 3: Using Existing Infrastructure

**For users with nginx/HAProxy:**

The package provides example configurations for nginx and HAProxy. Users can integrate into their existing reverse proxy setup.

---

## What Changed in Core Cockpit?

The core change is **minimal** - only one function in `cockpitauth.c`:

```c
// In cockpit_auth_steal_authorization():
// Check for Tailscale-User-Login header first
gchar *tailscale_user = g_hash_table_lookup (headers, "Tailscale-User-Login");
if (tailscale_user && cockpit_conf_string ("tailscale-sso", "action") != NULL)
  {
    // Create synthetic authorization header
    gchar *encoded = g_base64_encode ((const guchar *)tailscale_user, strlen (tailscale_user));
    line = g_strdup_printf ("Tailscale-SSO %s", encoded);
    g_free (encoded);
  }
```

**This change:**
- Is ~15 lines of code
- Is generic (supports any custom header-based auth)
- Could be upstreamed as a feature
- Is **not required** if using the proxy (Option 1)

---

## Building the External Package

### Prerequisites

```bash
# For the base package
dnf install python3 rpm-build

# For the proxy subpackage
dnf install golang >= 1.18
```

### Build Process

```bash
# 1. Create source tarball
cd external-package/
tar czf cockpit-auth-tailscale-1.0.0.tar.gz \
  cockpit-auth-tailscale \
  tailscale-cockpit-proxy.go \
  conf.d/ \
  systemd/ \
  patches/ \
  README.md \
  SETUP.md \
  LICENSE

# 2. Build RPM
rpmbuild -ba --define "with_proxy 1" cockpit-auth-tailscale.spec

# This creates:
# - cockpit-auth-tailscale-1.0.0-1.noarch.rpm (base package)
# - cockpit-auth-tailscale-proxy-1.0.0-1.x86_64.rpm (proxy subpackage)
```

### Distribution

```bash
# Users can install just the auth command:
dnf install cockpit-auth-tailscale

# Or with the proxy (recommended):
dnf install cockpit-auth-tailscale-proxy
```

---

## Installation and Usage

### For End Users

**Complete installation (tsnet method - RECOMMENDED):**

```bash
# 1. Install package
dnf install cockpit-auth-tailscale-tsnet

# 2. Configure user mapping
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin"}'
EOF

# 3. Enable proxy
systemctl daemon-reload
systemctl enable --now cockpit-tsnet-proxy

# 4. Authorize the node (one-time, check logs for URL)
journalctl -u cockpit-tsnet-proxy -f

# Done! Access at: https://cockpit.your-tailnet.ts.net
```

**No Tailscale Serve configuration needed!**

---

## Advantages of External Package

### For Maintainers

1. **Independent release cycle** - Update without waiting for Cockpit releases
2. **Easier testing** - Test against multiple Cockpit versions
3. **Focused scope** - Only Tailscale SSO, no other concerns
4. **Community contributions** - Easier for community to contribute

### For Users

1. **Easy installation** - Simple `dnf install`
2. **No core modifications** - Cockpit stays pristine (with proxy option)
3. **Clear documentation** - Focused on one feature
4. **Optional integration** - Can patch core if desired

### For Cockpit Project

1. **Reduced core complexity** - Feature is external
2. **Easier maintenance** - No Tailscale-specific code in core
3. **Could upstream later** - Patch is generic and could be integrated

---

## Upstreaming Path

The ~30-line patch could be submitted to Cockpit upstream as:

**"Add support for custom authentication headers"**

This is a generic feature that would benefit other SSO providers too (not just Tailscale). Any reverse proxy could then add custom headers for authentication.

If upstreamed, the external package would require zero modifications to cockpit-ws.

---

## Comparison Table

| Aspect | Core Integration | External (tsnet) | External (Simple Proxy) | External (with patch) |
|--------|-----------------|------------------|------------------------|---------------------|
| Cockpit modifications | Required | **None** ✅ | **None** ✅ | Optional |
| Installation | One package | Two packages | Two packages | One or two |
| Setup complexity | Medium | **Very easy** ✅ | Medium | Medium |
| Security | Good | **Best** ✅ | Good | Good |
| Performance | Best | Very good | Very good | Best |
| Tailscale config | None | **None** ✅ | Serve required | Serve required |
| Maintenance | Coupled | Independent | Independent | Independent |
| Flexibility | Less | **Most** ✅ | High | High |

---

## Recommendation

**For an external package, use Option 1 (tsnet) as the primary/default installation method:**

1. Build RPM with base + tsnet subpackage (+ optional simple proxy)
2. Document tsnet method as recommended approach
3. Provide simple proxy for users who don't want extra node
4. Provide patch as alternative for advanced users
5. Consider submitting patch upstream for future integration

This gives users:
- ✅ **Easiest setup** - one service, no Tailscale Serve config
- ✅ **Most secure** - cryptographically verified identities
- ✅ Zero-modification deployment
- ✅ Clean separation from core
- ✅ Easy to install and maintain
- ✅ Multiple integration options

---

## Next Steps

### To Create the External Package:

1. ✅ **Done** - Create package structure (this directory)
2. ✅ **Done** - Write auth command
3. ✅ **Done** - Write simple proxy
4. ✅ **Done** - Write tsnet proxy
5. ✅ **Done** - Write RPM spec (3 subpackages)
6. ✅ **Done** - Write comprehensive documentation
7. **TODO** - Add LICENSE file
8. **TODO** - Test on RHEL/Fedora
9. **TODO** - Create GitHub repository
10. **TODO** - Publish to Copr or similar
11. **TODO** - Consider upstreaming patch

### To Test:

```bash
# Build both tsnet and simple proxy subpackages
rpmbuild -ba --define "with_tsnet 1" --define "with_proxy 1" cockpit-auth-tailscale.spec

# Install tsnet version (recommended)
sudo dnf install ~/rpmbuild/RPMS/noarch/cockpit-auth-tailscale-*.rpm \
                 ~/rpmbuild/RPMS/x86_64/cockpit-auth-tailscale-tsnet-*.rpm

# Configure user mapping (optional)
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"user@example.com":"admin"}'
EOF

# Start and authorize
systemctl daemon-reload
systemctl enable --now cockpit-tsnet-proxy

# Check logs for auth URL and authorize the node
journalctl -u cockpit-tsnet-proxy -f

# Access at: https://cockpit.your-tailnet.ts.net
```

---

## Conclusion

**Yes, this absolutely can and should be an external package!**

The **tsnet-based approach** (recommended) provides:
- ✨ **Easiest setup** - no Tailscale Serve configuration needed
- 🔒 **Most secure** - cryptographically verified user identities
- 🚀 **Clean separation** from Cockpit core
- ⚡ **Zero modifications** required to cockpit-ws
- 📦 **Easy packaging** and distribution
- 👥 **Simple user installation** - one command to install, one to start

Alternative approaches (simple proxy, nginx/HAProxy, or optional patch) provide flexibility for different deployment scenarios.

The total external package is ~700 lines of code plus comprehensive documentation, making it very maintainable and focused.
