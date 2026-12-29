# Upgrade and roll back

How to move a HoppyBrew install that runs from the published image,
`ghcr.io/boroylab/hoppybrew` (`docker-compose.example.yml` in the repository
root), to a newer release, and how to go back if the new one misbehaves.

The example compose file pins the image to a release through `HOPPYBREW_TAG`
in `.env`, never `latest`, so nothing changes until you change that value.
Database migrations run by themselves when the app container starts.

**You installed with the one file `compose.yaml`** ([Install HoppyBrew](../../docs/install.md))?
Then there is no `.env`. Where this page says to set `HOPPYBREW_TAG`, change the
number at the end of this line in `compose.yaml` instead, and keep the rest of the
file, because your own settings are in it:

```yaml
    image: ghcr.io/boroylab/hoppybrew:${HOPPYBREW_TAG:-2.19.2}
```

In every command leave out `-f docker-compose.example.yml`. The database and its
user have the names the commands use. To go back you need none of them: a backup from
**Settings > Backup** is enough, as
[Install HoppyBrew](../../docs/install.md#go-back-to-the-version-before) shows.

## The image has moved

HoppyBrew moved from the GitHub organisation `hoppybrew` to `boroylab` at the end
of 2026, and its image with it. An install from before that names the old image
and gets no new versions until you change it. In your compose file, find the line

```yaml
image: ghcr.io/hoppybrew/hoppybrew:...
```

and write `boroylab` for the first `hoppybrew`. Keep what follows the colon:

```yaml
image: ghcr.io/boroylab/hoppybrew:...
```

Then run `docker compose pull` and `docker compose up -d` as for any upgrade. The
database and the uploads are not touched.

## Before you upgrade

1. Read the release notes (GitHub Releases, or `CHANGELOG.md`) for the version
   you are moving to. A release that changes the database schema says so.
2. Note the version you run now: `HOPPYBREW_TAG` in `.env`, the number in
   `compose.yaml`, or ask the app:

   ```bash
   curl -s localhost:3010/health
   # {"status": "ok", "detail": "...", "version": "2.19.2", "revision": "655502a4c1d2"}
   ```

   `version` is the release, `revision` the first 12 characters of the commit
   the image was built from.
3. Back up the database. This dump is your way back if the new release
   migrates the schema and you then need to return to the old one:

   ```bash
   docker compose -f docker-compose.example.yml exec -T db \
     pg_dump -U postgres hoppybrew_db | gzip > hoppybrew-$(date +%Y%m%d-%H%M).sql.gz
   ```

   (Use your own `DATABASE_USER` / `DATABASE_NAME` if you changed them.)
   Look whether it worked: a dump that failed leaves a file behind as well.

   ```bash
   gunzip -c hoppybrew-<timestamp>.sql.gz | tail -n 5
   # has to say: PostgreSQL database dump complete
   ```

   Uploaded pictures and attachments live in the `uploads` volume. An upgrade
   may add files to it (the photos of recipes move there from the database)
   and leaves the others alone, but include the volume in your
   [regular backups](../BACKUP_RESTORE_GUIDE.md).

## Upgrade

1. Set the new version in `.env` (or in `compose.yaml`, as above):

   ```bash
   HOPPYBREW_TAG=2.19.2
   ```

2. Pull and restart:

   ```bash
   docker compose -f docker-compose.example.yml pull app
   docker compose -f docker-compose.example.yml up -d
   ```

3. Check that the new build is the one answering, not just that something is
   healthy:

   ```bash
   curl -s localhost:3010/health
   ```

   `status` must be `ok` and `version` the release you set. If the app does
   not come up, `docker compose -f docker-compose.example.yml logs app` shows
   why; a migration that fails stops startup on purpose, with the reason in
   the log.

## Roll back

1. Set `HOPPYBREW_TAG` back to the version you ran before and restart:

   ```bash
   docker compose -f docker-compose.example.yml up -d
   ```

2. Check `/health` again: `version` must be the old release.
3. **If the newer release migrated the database**, the old code may not
   understand the new schema (the app refuses to start, or pages fail).
   Restore the dump you took before upgrading, with the app stopped. The
   database of the newer release is kept under another name:

   ```bash
   docker compose -f docker-compose.example.yml stop app
   docker compose -f docker-compose.example.yml exec -T db \
     psql -v ON_ERROR_STOP=1 -U postgres -d postgres \
     -c 'ALTER DATABASE hoppybrew_db RENAME TO hoppybrew_newer' \
     -c 'CREATE DATABASE hoppybrew_db'
   gunzip -c hoppybrew-<timestamp>.sql.gz | \
     docker compose -f docker-compose.example.yml exec -T db \
     psql -q -v ON_ERROR_STOP=1 -U postgres -d hoppybrew_db
   docker compose -f docker-compose.example.yml start app
   ```

   **No dump, but a file from Settings > Backup** that you made before upgrading? Leave
   out the line with `gunzip` and the two after it. The old version then starts empty. Sign
   in as at a first start (`HOPPYBREW_ADMIN_PASSWORD`, or the password in the log) and
   restore the file in **Settings > Backup**.

   When all is well, remove the other one with
   `psql -U postgres -d postgres -c 'DROP DATABASE hoppybrew_newer'`.

   Anything recorded after the dump or the backup (new readings from a device, brew-day
   notes) is not in HoppyBrew after this. If a fermentation is running, export its readings
   first (`GET /api/batches/{id}/fermentation/readings`).

## Pinning an exact build

Besides the release tags (`2.1.0`, `2.1`, `2`), every commit on `main` is
published as `sha-<first 7 characters>`, for example `sha-655502a`. Setting
`HOPPYBREW_TAG` to one of those runs exactly that build; it is meant for
testing a fix before it is released, not for everyday use.
