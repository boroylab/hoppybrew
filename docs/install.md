# Install HoppyBrew

HoppyBrew runs on a computer of yours that stays on while you use it: a PC, a
Raspberry Pi, a NAS or a server. Your phone and other computers open it in the
browser. You need one file and nothing to fill in.

## 1. Get Docker

Docker is the free program that runs HoppyBrew.

- **Windows or Mac**: install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
  and start it. In its settings, let it start when you sign in to the computer.
- **Raspberry Pi**: a Pi 4 or 5 with the **64-bit** Raspberry Pi OS. In a terminal:

  ```bash
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker $USER
  ```

  Then restart the Pi. An SSD wears less than an SD card.
- **NAS**: install the Docker app of your NAS. On a Synology it is called Container
  Manager.
- **Linux server**: [Docker Engine](https://docs.docker.com/engine/install/) with the
  Compose plugin.

## 2. Start HoppyBrew

Make a folder called `hoppybrew` and download
[compose.yaml](https://github.com/boroylab/hoppybrew/releases/latest/download/compose.yaml)
into it. Open a terminal in that folder and type:

```bash
docker compose up -d
```

On a NAS, make a new project in the Docker app instead and give it the file. The first
start downloads HoppyBrew and takes a few minutes.

## 3. Open it

Open <http://localhost:3010> on that computer, or `http://<its address>:3010` from
another one in the house. Choose your name and password, and you are in. If it
[asks for a code](#it-asks-for-a-code), that is in HoppyBrew's log. Instead you can:

- **restore a backup** from another computer, or
- **look around first** in a made-up brewery. You remove it with one click.

**For your phone**, open HoppyBrew by the computer's address instead of `localhost`.
**Getting started** then shows a square to point the phone's camera at. If the phone
cannot reach it, the computer's firewall is the usual reason: allow port 3010 in your
own network.

It works in the phone's browser now. For an app on the home screen, or HoppyBrew where there
is no connection, you need one more step: [the app on your phone](#the-app-on-your-phone).

## The app on your phone

A browser allows some things only at an address that starts with **https://**:

- HoppyBrew as an app on the home screen,
- opening it without a connection, such as the [Tasting Journal](tasting-journal.md) on a
  trip,
- the browser's own notifications,
- a screen that stays on while a brew-day timer runs.

The address from step 3 starts with `http://`. Everything else works there.

An easy way to get https at home is [Tailscale](https://tailscale.com). It is free for
personal use, connects your own devices with each other, and nothing is opened in your
router. It also works from outside the house.

1. Install Tailscale on the computer that runs HoppyBrew and on your phone, and sign in on
   both with the same account.
2. On the computer, type this in a terminal. On Linux write `sudo` in front:

   ```bash
   tailscale serve --bg 3010
   ```

   The first time it shows a link where you allow https for your network. The name of the
   computer is then in a public list of certificates, so give it one that says nothing
   about you.
3. It answers with an address like `https://mycomputer.tail1234.ts.net`. Open that on the
   phone, with Tailscale switched on, and sign in.
4. In the browser's menu choose **Install app** or **Add to home screen**.

It goes on after a restart of the computer. `tailscale serve --bg 3010 off` ends it.

The phone sees this as a new address. Do you have drinks in the Tasting Journal that still
wait on the phone? Open the old address first and let them upload. For notifications that
open the right page, save **Settings → Notifications** once at the new address.

You have a domain of your own? Then use a
[reverse proxy with HTTPS](deployment/reverse-proxy.md).

## It asks for a code

The code makes sure that nobody else can take your new HoppyBrew. With Docker Desktop it
always asks, on Linux when you open it on the computer itself, from outside your home, or
more than an hour after the start. The code is in HoppyBrew's log, which only you can see.
In the same terminal, type:

```bash
docker compose logs app
```

In Docker Desktop or on a NAS you also find it in the app: click the HoppyBrew container
and open its log. After a restart there is a new code. Once you have chosen a name and
password, the page is gone.

## Nobody knows the password any more

Another administrator can give you a new one under **Users**. Is there none, add these
three lines under `environment:` of `app` in `compose.yaml`, with the name you sign in with
and a new password of at least 8 characters:

```yaml
      HOPPYBREW_ADMIN_RESET: "true"
      HOPPYBREW_ADMIN_USERNAME: "anna"
      HOPPYBREW_ADMIN_PASSWORD: "a-new-password"
```

Is there a `$` in your new password? Write `$$` for it in this file, or Docker cuts the
password off there.

Run `docker compose up -d` and sign in. Then take the three lines out again and run it once
more. Forgot the name as well? HoppyBrew's log (`docker compose logs app`) names the
administrators when no account has the name in the file.

## Go back to the version before

Does an update give you trouble? The backup you made before it takes you back.

1. In the folder with `compose.yaml`, stop HoppyBrew with `docker compose down`.
2. Change two things in `compose.yaml`:
   - The line `name: hoppybrew`. Give it a name you did not use before, such as
     `name: hoppybrew-back`. HoppyBrew then starts empty, and the data of the newer version
     stays on the computer under the old name.
   - The version number at the end of the `image: ghcr.io/boroylab/hoppybrew` line, to the
     one you had.
3. Run `docker compose up -d`, open HoppyBrew and choose **Restore a backup** on the welcome
   page. Then sign in with your name and password from then.

On a NAS, stop the project in the Docker app instead, and make a new one with another name
and the changed file.

What you added after the backup is not in the old version. To see it again, stop HoppyBrew,
put both lines back and start it. The keys for the AI chat, notifications and YouTube are not
in a backup, so enter them again.

A backup made **after** the update does not work here: an older version cannot read it. Do you
have no other one? Then stay on the newer version, and
[tell us what is wrong](https://github.com/boroylab/hoppybrew/issues/new/choose).

## Later

- **Back up** in **Settings → Backup**, and keep the file somewhere else. See
  [Backup and restore](backup.md).
- **Update**: make a backup, and keep the file: it is your way back. In `compose.yaml` find
  the line that starts with `image: ghcr.io/boroylab/hoppybrew`. Write down the version number
  at its end, and change it to that of the
  [newest release](https://github.com/boroylab/hoppybrew/releases/latest), and run
  `docker compose up -d` again. Leave the rest of the file as it is: your own settings are in
  it. When a release needs another change in the file, its notes say so.
- **Go back** to the version from before with that backup:
  [here is how](#go-back-to-the-version-before).
- **Stop** with `docker compose down`. Your data stays. `docker compose down -v` deletes it.
- **Settings**: add a line under `environment:` in `compose.yaml`. They are listed in
  [`.env.example`](../.env.example). To use another port, change `3010` in the file.
- **From outside the house**: use [Tailscale](#the-app-on-your-phone) or another VPN, or a
  [reverse proxy with HTTPS](deployment/reverse-proxy.md). Do not open port 3010 in your
  router.

## What the file does

It starts two containers, HoppyBrew and its database. On the first start the database
container makes up the two secrets HoppyBrew needs, and keeps them in the `secrets` volume
on your computer. They are not shown anywhere. The volumes `database` and `files` hold
your data. All three belong together: the database does not open without its secret.

**You already run HoppyBrew** with `docker-compose.example.yml` and a `.env` file? That
goes on working and there is no need to change. To move anyway, make a backup, stop the old
one, start this one in another folder and restore the backup on the welcome page. Your data
in the old volumes is not touched.
