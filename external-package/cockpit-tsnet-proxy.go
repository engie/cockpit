// Cockpit proxy that joins your tailnet as a node and provides Tailscale SSO
// Uses tsnet to become a Tailscale node and get user identity directly
//
// Build: go build -o cockpit-tsnet-proxy cockpit-tsnet-proxy.go
// Usage: ./cockpit-tsnet-proxy -hostname cockpit-proxy -backend 127.0.0.1:9090

package main

import (
	"encoding/base64"
	"flag"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strings"

	"tailscale.com/tsnet"
)

var (
	hostname    = flag.String("hostname", "cockpit-proxy", "Hostname for this Tailscale node")
	backendAddr = flag.String("backend", "127.0.0.1:9090", "Cockpit backend address")
	httpPort    = flag.String("port", "443", "Port to listen on (443 or 80)")
	stateDir    = flag.String("state-dir", "/var/lib/cockpit-tsnet", "Directory for Tailscale state")
	verbose     = flag.Bool("v", false, "Verbose logging")
)

func handleRequest(ts *tsnet.Server, backendURL *url.URL) http.HandlerFunc {
	proxy := httputil.NewSingleHostReverseProxy(backendURL)

	// Custom director to add Tailscale authentication
	originalDirector := proxy.Director
	proxy.Director = func(req *http.Request) {
		originalDirector(req)

		// Preserve headers needed for WebSocket upgrade
		if strings.ToLower(req.Header.Get("Upgrade")) == "websocket" {
			req.Header.Set("Connection", "Upgrade")
		}
	}

	// Get LocalClient for WhoIs queries
	lc, err := ts.LocalClient()
	if err != nil {
		log.Fatalf("Failed to get LocalClient: %v", err)
	}

	return func(w http.ResponseWriter, r *http.Request) {
		// Get Tailscale user info from the connection using WhoIs
		whois, err := lc.WhoIs(r.Context(), r.RemoteAddr)
		if err != nil {
			log.Printf("Failed to get WhoIs info for %s: %v", r.RemoteAddr, err)
			http.Error(w, "Authentication required", http.StatusUnauthorized)
			return
		}

		if whois.UserProfile.LoginName == "" {
			log.Printf("No Tailscale user found in request from %s", r.RemoteAddr)
			http.Error(w, "No Tailscale authentication", http.StatusUnauthorized)
			return
		}

		if *verbose {
			log.Printf("Authenticated Tailscale user: %s (%s) from %s",
				whois.UserProfile.LoginName,
				whois.UserProfile.DisplayName,
				r.RemoteAddr)
		}

		// Create Authorization header with Tailscale user
		encoded := base64.StdEncoding.EncodeToString([]byte(whois.UserProfile.LoginName))
		r.Header.Set("Authorization", "Tailscale-SSO "+encoded)

		// Also pass through Tailscale headers for debugging/logging
		r.Header.Set("X-Tailscale-User-Login", whois.UserProfile.LoginName)
		r.Header.Set("X-Tailscale-User-Name", whois.UserProfile.DisplayName)
		if whois.UserProfile.ProfilePicURL != "" {
			r.Header.Set("X-Tailscale-User-Profile-Pic", whois.UserProfile.ProfilePicURL)
		}

		proxy.ServeHTTP(w, r)
	}
}

func main() {
	flag.Parse()

	// Create tsnet server
	ts := &tsnet.Server{
		Hostname: *hostname,
		Dir:      *stateDir,
		Logf:     func(format string, args ...interface{}) {
			if *verbose {
				log.Printf(format, args...)
			}
		},
	}
	defer ts.Close()

	log.Printf("Starting Cockpit Tailscale proxy...")
	log.Printf("Hostname: %s", *hostname)
	log.Printf("Backend: %s", *backendAddr)

	// Parse backend URL
	backendURL, err := url.Parse("http://" + *backendAddr)
	if err != nil {
		log.Fatalf("Invalid backend address: %v", err)
	}

	// Create HTTP server with handler that has access to tsnet server
	handler := handleRequest(ts, backendURL)
	httpServer := &http.Server{
		Handler: handler,
	}

	// Listen on the tailnet
	var listener net.Listener
	if *httpPort == "443" {
		listener, err = ts.ListenTLS("tcp", ":443")
		log.Printf("Listening on tailnet (HTTPS)...")
	} else {
		listener, err = ts.Listen("tcp", ":"+*httpPort)
		log.Printf("Listening on tailnet (HTTP on port %s)...", *httpPort)
	}

	if err != nil {
		log.Fatalf("Failed to listen: %v", err)
	}

	log.Printf("Proxy ready! Access at: https://%s.your-tailnet.ts.net", *hostname)
	log.Printf("Will proxy to: %s", backendURL)

	if err := httpServer.Serve(listener); err != nil {
		log.Fatalf("Server failed: %v", err)
	}
}
