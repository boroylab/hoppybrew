"""Writes the answers the form check of the web app gets instead of a server.

    cd services/backend
    python -m tests.brewery_for_the_forms > ../nuxt3-shadcn/test/fixtures/brewery.json

It is the demo brewery with one more of what the demo leaves out: every GET of the
app, as the app answers it. Run it again when a page asks for something new;
``breweryServer().unknown`` in ``test/utils/wholeApp.ts`` has what it did not get.
"""

import json
import re
import sys

from config import settings
from tests.entries_world import READS, World, sqlite_engine

#: Made besides the demo, so that their pages have something to edit.
MORE = (
    "/mash", "/mash/{profile_id}/steps", "/references", "/substitutes/groups",
    "/substitutes/groups/{group_id}/entries", "/yeast-strains", "/yeast-harvests",
    "/style-categories", "/library/hops", "/library/fermentables", "/library/yeasts", "/library/miscs",
    "/batches/{batch_id}/tasks", "/batches/{batch_id}/steps", "/batches/{batch_id}/annotations",
    "a journal entry", "an attachment", "a video", "an order line",
)
#: Sent as a POST but changes nothing: what it answers to what a recipe's page first asks.
ASKS = {"/make-it-mine/figures": {"batch_size": 20}, "/share": {}}
#: Long, and no form reads more than the first few.
FEW = 5


def rows_of(answer) -> list:
    if isinstance(answer, dict):
        answer = next((v for v in answer.values() if isinstance(v, list)), [])
    return [row for row in answer if isinstance(row, dict) and "id" in row] if isinstance(answer, list) else []


def shortened(path: str, answer):
    many = path.endswith(("/readings", "/chart-data", "/carbonation")) or path.startswith("/recipes/")
    if isinstance(answer, dict):
        return {name: shortened(path, value) for name, value in answer.items()}
    return answer[:FEW] if many and isinstance(answer, list) else answer


def answers(world: World) -> dict:
    found: dict = {}

    def ask(url: str) -> None:
        answer = world.call("get", url)
        if answer.status_code == 200 and "json" in answer.headers.get("content-type", ""):
            found[url] = answer.json()

    for path in READS:
        if "{" not in path:
            ask(path)
    for path in READS:
        if path.count("{") == 1:
            parent, below = path[: path.index("/{")], path[path.index("}") + 1:]
            one_of_each: dict = {}
            for row in rows_of(found.get(parent)):
                # A batch in every state, a recipe of every drink; one of the rest.
                kind = row.get("status") if parent == "/batches" else row.get("beverage_type")
                one_of_each.setdefault(kind, row["id"])
            for number in one_of_each.values():
                ask(f"{parent}/{number}{below}")
    # What sharing would make public is worked out here: nothing is asked of the address.
    settings.SHARED_RECIPES_URL = "https://recipes.example"
    for recipe in [url for url in found if re.fullmatch(r"/recipes/\d+", url)]:
        for path, body in ASKS.items():
            answer = world.call("post", recipe + path, json=body)
            if answer.status_code == 200:
                found[f"POST {recipe}{path}"] = answer.json()
    return {url: shortened(url, answer) for url, answer in sorted(found.items())}


def main() -> None:
    world = World(sqlite_engine())
    with world.open(), world.client:
        assert world.call("post", "/demo").status_code == 204
        world.ids["/batches"] = world.read("/batches")[0]["id"]
        world.ids["/recipes"] = world.read("/recipes")[0]["id"]
        for thing in MORE:
            world.one(thing)
        lines = [f"{json.dumps(url)}: {json.dumps(answer, ensure_ascii=False)}" for url, answer in
                 answers(world).items()]
    world.close()
    sys.stdout.write("{\n" + ",\n".join(lines) + "\n}\n")


if __name__ == "__main__":
    main()
