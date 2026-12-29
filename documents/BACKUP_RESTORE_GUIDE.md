# Back up and restore on the server

**The easy way is in the app:** **Settings → Backup** downloads everything as one
file and restores it. See [Backup and restore](../docs/backup.md). This guide is for
backups made on the server, such as one every night.

## What there is to keep

1. **The database**: recipes, batches, readings, stock, orders, tastings, accounts.
2. **The uploads**: the pictures of products and recipes, the attachments of recipes and
   orders, and the photos of the [Tasting Journal](../docs/tasting-journal.md). A copy of
   the database does not contain them.
3. **The `.env` file**, if you have one, with the passwords and keys.

You need the first two from about the same moment. A backup holds all your data and
everybody's account, so keep it private, and not only on the same computer.

The commands are for the folder with your compose file. Is that file called
`docker-compose.example.yml`, write `docker compose -f docker-compose.example.yml` for
`docker compose`. If you changed `DATABASE_USER` or `DATABASE_NAME`, use yours for
`postgres` after `-U` and for `hoppybrew_db`.

## Make a backup

```bash
docker compose exec -T db pg_dump -U postgres hoppybrew_db | gzip > database.sql.gz
docker compose exec -T app tar czf - -C /home/app/uploads --exclude=./.backup . > uploads.tar.gz
```

Look whether it worked. A dump that failed leaves a file behind as well, an empty one:

```bash
gunzip -c database.sql.gz | tail -n 5     # has to say: PostgreSQL database dump complete
tar tzf uploads.tar.gz | wc -l            # the number of files and folders
```

## Every night

Save this as `backup-hoppybrew.sh`, with your own two folders:

```bash
#!/bin/bash
# Stops at the first thing that fails, so that no old backup goes without a new one.
set -euo pipefail

cd /path/to/the/folder/with/your/compose/file
to=/path/to/backups/$(date +%Y%m%d-%H%M)

mkdir -p "$to"
docker compose exec -T db pg_dump -U postgres hoppybrew_db | gzip > "$to/database.sql.gz"
gunzip -c "$to/database.sql.gz" | tail -n 5 | grep -q 'database dump complete'
docker compose exec -T app tar czf - -C /home/app/uploads --exclude=./.backup . > "$to/uploads.tar.gz"

# Backups older than 30 days go.
find /path/to/backups -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +30 -exec rm -r {} +
echo "Backup made: $to"
```

Make it executable with `chmod +x backup-hoppybrew.sh`, run it once by hand, and then
let cron run it at 2 in the night (`crontab -e`):

```
0 2 * * * /path/to/backup-hoppybrew.sh >> /path/to/backup.log 2>&1
```

## Restore a backup

A dump belongs in an **empty** database. Loaded into the one you use, it changes nothing
that is there and adds some old rows between the new ones. So the present database is put
aside first, under another name.

Use the same HoppyBrew version as when the backup was made, or a newer one. A newer one
brings the data up to date when it starts.

```bash
# Look at the backup first.
gunzip -c database.sql.gz | tail -n 5     # has to say: PostgreSQL database dump complete

# The app must not be connected.
docker compose stop app

# Put the present database aside, and make an empty one.
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U postgres -d postgres \
  -c 'ALTER DATABASE hoppybrew_db RENAME TO hoppybrew_before' \
  -c 'CREATE DATABASE hoppybrew_db'

# The database, then the uploads. Stops at the first error.
gunzip -c database.sql.gz | \
  docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U postgres -d hoppybrew_db
docker compose run --rm -T --no-deps app tar xzf - -C /home/app/uploads < uploads.tar.gz

docker compose start app
```

Open HoppyBrew and look at your last batches. When all is well, the old database can go:

```bash
docker compose exec -T db psql -U postgres -d postgres -c 'DROP DATABASE hoppybrew_before'
```

If something is not right, stop the app, drop the new `hoppybrew_db` and rename
`hoppybrew_before` back.

**On another computer**, start HoppyBrew there once, so that it has its database and its
volumes, and then do the same.

## Try it now and then

A backup is only as good as the last time you restored one. The simplest test: install
HoppyBrew on another computer and restore there.
