# Running HoppyBrew behind a reverse proxy with HTTPS

HoppyBrew is one container that serves the web app and its API on one port
(8000 inside the container). It speaks plain HTTP. Put a reverse proxy in front
of it to get HTTPS, and keep the app's own port closed to everything except the
proxy.

Only want HTTPS at home, for the app on your phone? The installation guide has
[an easier way](../install.md#the-app-on-your-phone), without a name of your own or an
open port.

This guide uses `hoppybrew.example.com` for the public name and `192.0.2.10`
for the server's LAN address. Replace them with your own.

## Which file you have

There are two ways to run HoppyBrew, and a setting has another place in each:

| | `compose.yaml` ([installation guide](../install.md)) | `docker-compose.example.yml` with `.env` |
|---|---|---|
| A setting | a line under `environment:` of `app`, such as `PRODUCTION: "true"` | a line in `.env`, such as `PRODUCTION=true` |
| The port | open to your home network | open to the computer itself only |
| The two secrets | made up at the first start | `SECRET_KEY` and `DATABASE_PASSWORD`, which you fill in |
| The first account | the welcome page asks for a name and a password | `admin`, with a password in the log |
| Your files | the volume `files` | the volume `uploads` |
| The database | the volume `database` | the volume `postgres_data` |

After a change, run `docker compose up -d` (with
`-f docker-compose.example.yml` for the second way). A restart is not enough: it does
not read the file again.

## The short version

1. Close the port to everything except the proxy. In `compose.yaml` change `0.0.0.0` to
   `127.0.0.1`, or HoppyBrew stays reachable without https beside the proxy.
   `docker-compose.example.yml` has it like that already.
2. Run Caddy or nginx on the same computer and proxy `https://hoppybrew.example.com`
   to `http://127.0.0.1:3010`.
3. Make the proxy **overwrite** `CF-Connecting-IP` with the real client address,
   unless Cloudflare is in front, and name the proxy in `TRUSTED_PROXIES`
   (see [Client addresses](#client-addresses)).
4. Set `AUTH_COOKIE_SECURE` and `PRODUCTION` to `true` once the app is only used
   over HTTPS.

In `compose.yaml` that is:

```yaml
    ports:
      - "127.0.0.1:${HOPPYBREW_PORT:-3010}:8000"
    environment:
      # ... the lines that are there already ...
      AUTH_COOKIE_SECURE: "true"
      PRODUCTION: "true"
      TRUSTED_PROXIES: "127.0.0.0/8,::1,172.16.0.0/12"
```

And in `.env`:

```sh
AUTH_COOKIE_SECURE=true
PRODUCTION=true
TRUSTED_PROXIES=127.0.0.0/8,::1,172.16.0.0/12
```

## Before you expose it

Defaults that already keep a home install safe:

- **Sign-in is required** (`AUTH_ENABLED=true`). Never set it to `false` on a
  reachable install: everybody would get full access.
- **There is no default admin password.** With `compose.yaml` the welcome page
  asks for a name and a password, and for a code from the log when it cannot tell
  that you are at home, as behind a proxy. Do that before you open HoppyBrew to the
  internet. With `docker-compose.example.yml` and `HOPPYBREW_ADMIN_PASSWORD` blank,
  the very first start creates the admin with a random password and prints it once
  in the container output (`docker compose -f docker-compose.example.yml logs app`).
  Sign in and change it under My Account. If you set the variable instead, use at
  least 8 characters, and unset it after the first start; the account stays.
- **The secrets are your own.** `compose.yaml` makes them up. In `.env`, use a long
  random `SECRET_KEY` and `DATABASE_PASSWORD`: the app refuses to start with a
  placeholder `SECRET_KEY`, and warns about a placeholder database password.
- **The database is not published.** The app reaches Postgres over the compose
  network only.

Yours to check: **the app's port.** Publish it on `127.0.0.1`, as above. Only use a LAN
address (`192.0.2.10:3010:8000`) if devices such as an iSpindel must reach the app
directly. Never open it in your router: the proxy is the only thing that should face
the internet.

Settings worth changing for an exposed install:

| Setting | Value | Why |
|---|---|---|
| `AUTH_COOKIE_SECURE` | `true` | The session cookie is only ever sent over HTTPS. The default `auto` decides per sign-in from the page's address, which is right while you still use plain HTTP on the LAN. |
| `PRODUCTION` | `true` | Turns off `/docs`, `/redoc` and `/openapi.json` completely. Without it they are only readable after signing in (`API_DOCS=signed-in`, the default since 2.1.0). |
| `TRUSTED_PROXIES` | your proxy's address | Whose word is taken for who the visitor is, and that the page came over HTTPS. See [Client addresses](#client-addresses). |
| `CORS_ORIGINS` | leave unset | The browser calls the API on the page's own address, so no cross-origin access is needed. Never use `*`. |

## Caddy

Caddy gets and renews a Let's Encrypt certificate by itself when
`hoppybrew.example.com` points at your server and ports 80 and 443 reach it.

```caddyfile
hoppybrew.example.com {
    encode zstd gzip

    reverse_proxy 127.0.0.1:3010 {
        # Overwrite, never pass on: the app's rate limits key on this header.
        # Delete this line only if Cloudflare is in front (see below).
        header_up CF-Connecting-IP {remote_host}
    }

    header {
        Strict-Transport-Security "max-age=31536000"
        X-Content-Type-Options "nosniff"
        X-Frame-Options "DENY"
        # The video library's YouTube player needs a referrer.
        Referrer-Policy "strict-origin-when-cross-origin"
        -Server
    }
}
```

For a LAN-only name that has no public DNS, use `tls internal` inside the site
block (Caddy's own CA; install its root certificate on your devices) or a DNS
challenge plugin for your DNS provider.

If Caddy runs in Docker on the same compose network as the app, proxy to
`app:8000` instead of `127.0.0.1:3010`, and drop the app's `ports:` entry.

## nginx

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name hoppybrew.example.com;
    location /.well-known/acme-challenge/ { root /var/www/certbot; }
    location / { return 301 https://$host$request_uri; }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;
    server_name hoppybrew.example.com;

    ssl_certificate     /etc/letsencrypt/live/hoppybrew.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/hoppybrew.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;

    # At least the largest request the app accepts: a recipe with a 20 MB
    # photo is about 28 MB of JSON. The app applies the exact limits itself.
    client_max_body_size 28M;

    # Headers the app does not set yet. proxy_hide_header first, so a newer
    # version that sends them itself does not end up with two copies.
    proxy_hide_header X-Frame-Options;
    proxy_hide_header X-Content-Type-Options;
    proxy_hide_header Referrer-Policy;
    proxy_hide_header Strict-Transport-Security;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-Frame-Options "DENY" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    location / {
        proxy_pass http://127.0.0.1:3010;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # Overwrite, never pass on: the app's rate limits key on this header.
        # Delete this line only if Cloudflare is in front (see below).
        proxy_set_header CF-Connecting-IP $remote_addr;
        # Large imports (a Brewfather export, a supplier catalogue) can take
        # a while to process.
        proxy_read_timeout 300s;
    }
}
```

Get the certificate with `certbot certonly --webroot -w /var/www/certbot -d
hoppybrew.example.com`, then `nginx -t && systemctl reload nginx`.

## Streamed answers

The optional [AI chat](../ai-chat.md#behind-a-reverse-proxy) sends its answers
piece by piece from `/api/ai/chat`, and so does reading a photo in the Tasting
Journal (`/api/journal/photos/{id}/read`). Both examples above pass them on as they
are: Caddy does not hold back a `text/event-stream`, and nginx follows the app's
`X-Accel-Buffering: no`. In a configuration of your own, do not buffer or
compress those paths, and allow at least 30 seconds between two pieces.

## Client addresses

The app limits sign-in attempts per client address. Behind a proxy, whoever opens
the connection is the proxy itself, so the app reads the client's address from the
proxy's headers: `CF-Connecting-IP`, or else `X-Forwarded-For`. Anybody can write such a
header, so it is believed only from an address in `TRUSTED_PROXIES`.

- **The proxy runs in a container** beside the app: nothing to set. Docker's own
  networks are believed.
- **The proxy runs on the computer itself**, as in the examples here: set
  `TRUSTED_PROXIES`. The app sees it at the address of Docker's gateway, which it does
  not believe by itself, because with an open port anybody can come through there. So
  close the port first.
- **The proxy runs on another computer**: add that computer's address, such as
  `192.0.2.10`.

Is something missing, the log names the address to add
(`docker compose logs app`): "A request from ... carried a proxy's header, which is
ignored". Until then everybody counts as one visitor, and one person's wrong passwords
can lock out the others for a while.

What the proxy sends has to be true as well:

- **Without Cloudflare**, a client can send its own `CF-Connecting-IP` and pick
  a new address for every attempt. The proxy must overwrite the header with the
  real client address, as both examples above do.
- **With Cloudflare** in front of your proxy, Cloudflare sets the header and it
  can be trusted, but only if nothing except Cloudflare can reach the proxy.
  Restrict the proxy to Cloudflare's address ranges, or use a Cloudflare Tunnel
  so the proxy is not reachable from the internet at all, and remove the
  overwrite line.

## Cloudflare Tunnel and Access

A Cloudflare Tunnel (`cloudflared`) can replace the public ports and the
certificate: point the tunnel's public hostname at `http://127.0.0.1:3010` (or
at your local proxy). Cloudflare Access in front of it adds a second sign-in.
HoppyBrew notices an expired Access session and offers a "Sign in again" button,
which goes through `/api/reauth`. That path must stay behind Access like every
other path.

Hydrometers cannot pass Access. Let them post to the app's LAN address
(`http://192.0.2.10:3010/api/ingest/...`) instead of the public name. That
needs the app port published on the LAN address, not on loopback.

## Data, ownership and the container user

The app runs as the user `app`, uid and gid **1000**, never as root.

- **Named volume** (`files` in `compose.yaml`, `uploads` in
  `docker-compose.example.yml`): nothing to do. A new volume belongs to `app`.
- **Host directory** (a bind mount such as `/srv/hoppybrew/uploads:/home/app/uploads`):
  the directory must be writable by uid 1000:

  ```sh
  sudo mkdir -p /srv/hoppybrew/uploads
  sudo chown -R 1000:1000 /srv/hoppybrew/uploads
  ```

  Otherwise photos, attachments and backups cannot be saved. HoppyBrew says so in its
  log at the start, and when you add one.

**Settings → Backup** puts these files and the database in one file: see
[Backup and restore](../backup.md).

## Extra container hardening (optional)

The app writes only to the uploads directory and to `/tmp`, so it runs with a
read-only root filesystem and no Linux capabilities. Add this to the `app`
service in your compose file:

```yaml
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
```

## Logs

Hydrometers send their token in the request (sometimes in the query string),
and request paths name your recipes and batches. Keep the proxy's access logs
private, and rotate them.

## Check it

```sh
curl -sI https://hoppybrew.example.com/ | grep -iE 'strict-transport|x-frame|x-content-type'
curl -fsS https://hoppybrew.example.com/health
# Must be 401: the API needs a sign-in.
curl -s -o /dev/null -w '%{http_code}\n' https://hoppybrew.example.com/api/recipes
# Must be 404 once PRODUCTION=true (401 without it: the docs need a sign-in).
curl -s -o /dev/null -w '%{http_code}\n' https://hoppybrew.example.com/openapi.json
```
