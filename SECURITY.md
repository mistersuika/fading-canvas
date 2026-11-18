# Security

This project is a local art piece. It does not call external services, does not take a file path from the viewer, and does not keep accounts, cookies, or personal data.

## What is stored

The live instance writes only the current worn surface, a wear map, and a view count into a local data directory. It never writes a restorable copy of the fresh painting. The image itself is generated from a numeric seed in the source code; no third-party picture is bundled.

## Network

The server binds to `127.0.0.1` by default, so it is reachable only on the same machine. Binding to another address is possible but warned against: anyone who can load the page or `/canvas.png` will permanently wear the work, and a public port would also expose the painting to scripted requests.

A modest global rate limit (five wear events per second) is applied so a tight request loop cannot grind the surface to dust in an instant. Requests over the limit still receive the current image, without adding wear.

## HTTP surface

Only `/`, `/canvas.png`, `/wear.png`, and `/status.json` are served. Other paths, including anything that looks like a parent directory or a state file, return 404. `HEAD` does not wear the painting. There is no upload endpoint and no query parameter that changes a file path.

Responses are sent with `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and a Content-Security-Policy that allows no third-party scripts, fonts, or images. The page uses no JavaScript.

## What this is not

This is not a secrecy tool, a self-destructing message service, or a guarantee that a displayed image cannot be copied by a screenshot. Looking wears the unique live instance; it does not prevent someone from saving what they just saw.
