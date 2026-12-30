# Write an integration

An integration teaches Slicebook to talk to something else: another manager of spools, another kind of printer,
another way to work out a cost. It is a folder in `backend/slicebook/integrations/`, and it becomes part of Slicebook with
a [pull request](../../CONTRIBUTING.md). Slicebook never loads code from elsewhere
([ADR 0005](../adr/0005-built-in-integrations.md)).

## The idea

**Slicebook asks, the integration answers.** It never sees the database, the accounts nor the projects, and it never
decides anything ([ADR 0020](../adr/0020-integration-contract.md)). What it can do is a list of questions, in
[`contract.py`](../../backend/slicebook/integrations/contract.py):

| Class | Questions |
| --- | --- |
| `FilamentSource` | Which spools are there? |
| `CostProvider` | What does this print cost, and what would it sell for? |
| `PrinterSource` | What are you doing? What ended since, or lately? What does this file hold? |

There is nothing to do in the interface: it makes the form from your settings, and shows your spools, costs or
printers like any others.

## An example

A manager of spools called Shelf, whose API gives `GET /spools`.

```
backend/slicebook/integrations/shelf/
  __init__.py       a line that says what it is
  manifest.toml
  integration.py
  locales/en.json
  locales/fr.json
```

`manifest.toml` is read without running anything. `outgoing` says that it talks to something else:

```toml
id = "shelf"
name = "Shelf"
capabilities = ["filament_source"]
outgoing = true
```

`integration.py`:

```python
"""Reads the spools of a Shelf server."""

from pydantic import BaseModel, SecretStr, ValidationError

from slicebook.integrations.bounds import Amount, Count, Word
from slicebook.integrations.contract import FilamentSource, IntegrationError, Problem, Spool
from slicebook.integrations.outgoing import Address, Outgoing


class Settings(BaseModel):
    """What the form asks, in this order."""

    address: Address
    token: SecretStr | None = None


class _Spool(BaseModel):
    """A spool, as Shelf describes it."""

    id: Count
    name: Word
    material: Word | None = None
    grams_left: Amount | None = None


class Shelf(FilamentSource):
    """A Shelf server."""

    settings_type = Settings

    def __init__(self, settings: Settings) -> None:
        token = settings.token.get_secret_value() if settings.token else ""
        self._server = Outgoing(
            settings.address.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"} if token else None,
        )

    def check(self) -> None:
        """Asked when it is switched on, to say at once what is wrong."""
        self.spools()

    def spools(self) -> list[Spool]:
        """Those that can be used."""
        answer = self._server.get("/spools")
        try:
            found = [_Spool.model_validate(one) for one in answer]
        except (TypeError, ValidationError) as exc:
            raise IntegrationError(Problem.UNEXPECTED) from exc
        return [
            Spool(
                id=str(one.id),
                name=one.name,
                material=one.material,
                color=None,
                left=one.grams_left,
                price_per_kg=None,
                location=None,
            )
            for one in found
        ]


INTEGRATION = Shelf
```

`locales/en.json` holds its name, a summary, a help text, and a label for each setting. `<setting>_hint` is optional:

```json
{
  "address": "Address",
  "address_hint": "For example http://192.168.1.10:9000.",
  "help": "Choose a spool when you write a print down. Slicebook only reads Shelf.",
  "name": "Shelf",
  "summary": "Your spools, and what is left of them",
  "token": "Token",
  "token_hint": "Encrypted here, and never shown again."
}
```

Start the server again: Shelf is in **Settings > Integrations**. The tests of Slicebook take this example out of this
page and run it, so it works as it is.

## What to know

**Settings.** The form follows the types: `Address` for an address, `SecretStr`, or `SecretStr | None`, for what must be encrypted,
`float` or `int` for a number, text for the rest. A field without a default is required.

A long form is easier to read in two groups, side by side: `Annotated[float, Group("sale")]` puts a setting in the group
whose title is `group_sale` in your texts. `Suggestion.FAILED_PRINTS`, next to it, proposes the share of failed prints of
the journal under the field.

**Spools.** A print keeps the `id` of its spools, so it never becomes the one of another spool. If yours gives the number of a
deleted spool again, add a dash and what tells them apart, such as the date that the spool was added: people only see what comes
before the dash. `added_at` is that date. `price_per_kg` is the price of a kilogram, so divide by the weight that the price was given for. If yours says
that a spool is worth nothing, give the price of its kind with `zero_price=True`: people are warned. When one colour does not say
what a filament looks like, give a `Look`: its colours, whether they run side by side, and its finishes. `color` is then the first one
([ADR 0043](../adr/0043-what-a-filament-looks-like.md)).

**Costs.** `CostProvider.cost` gets a `Work`: how long, which filament, how many plates, and whether the print was written down
or is only an estimate. Answer with a `Cost`: a total, its parts, the numbers they come from, and a `Sale` apart, or `None`
([ADR 0025](../adr/0025-cost-and-sale.md)). The interface knows the names of the parts of
[the one that comes with Slicebook](../../backend/slicebook/integrations/cost/integration.py), and shows others as they are.

`Work.filament` has one `Used` for each filament ([ADR 0027](../adr/0027-prices-by-material.md)): its weight, its material and,
when a spool says it, its price. Answer with as many `FilamentCost` in `Cost.filaments`, in the same order, and people see what
each one costs. To ask for the price of each material, give a setting the type `MaterialPrices`: Slicebook makes one field for each
material of the sliced files, except those whose spools have a price. Its keys are written like `Used.material`.

A complete object is priced too ([ADR 0035](../adr/0035-a-complete-object.md)). `Work.hardware` is then the price of what is bought ready made for it,
such as screws, in the same currency as your total: add it to the total as it is, as a part of its own. It is 0 for a single file.

A printer may have its own prices ([ADR 0026](../adr/0026-prices-of-each-printer.md)). `printer_type` is a Pydantic model
of what you want to know of each one, where every field is `float | None` with `None` by default: empty means as in your settings.
Slicebook asks for it in **Settings > Printers**, with your texts, and gives it back in `Work.printer` when something was typed.
Without `printer_type`, all printers cost the same.

**Requests.** Only go out through `Outgoing`. It has limits of time and size, never follows a redirection, and turns
failures into messages that people understand. It never logs an address. Something that does not speak HTTP needs its own way out, with
the same limits, in a file of its own that is easy to read again: see
[`link.py`](../../backend/slicebook/integrations/bambulab/link.py) and [ADR 0042](../adr/0042-a-bambu-lab-printer.md). Open an issue first.

**What makes no sense.** Describe an answer with the types of [`bounds.py`](../../backend/slicebook/integrations/bounds.py) and not with
`str`, `int` or `float`: they refuse a text without an end, infinity and what no database can hold. What answers may be broken, or something else than what people
believe ([ADR 0050](../adr/0050-what-comes-from-outside-is-bounded.md)). Refuse the whole answer rather than guess, and look at a list up to a number that
nobody reaches. A way out of your own uses [`Patience`](../../backend/slicebook/integrations/patience.py): the timeout of a socket starts again with each byte.

**Who gets the secret.** A printer that can prove who it is, with the serial number of its certificate for example, gives it in `proof`.
Slicebook keeps a fingerprint of it once the printer took the secret, and gives `expect` a question to ask at each connection: is this the right
one? Ask it before you send the secret, and raise `Problem.ANOTHER` when the answer is no. Without `proof`, nothing changes.

**What stays open.** An integration that keeps a connection closes it in `close`. It may still be asked something afterwards, and then opens
it again.

**Only read.** `Outgoing` has no way to change something elsewhere, and it stays that way
([ADR 0028](../adr/0028-spools-are-read.md)). What people manage in another application is changed there.

**Failures.** Raise `IntegrationError` with a `Problem`. The settings show it, and the rest of Slicebook goes on. Any
other exception is caught too, and shown as a mistake of the integration.

**What you do not know.** Give `None`. The interface leaves it out, and does not guess.

**Printers.** Only read. The contract has no question that would move something, and it stays that way
([ADR 0021](../adr/0021-printers-are-read.md)). With `several = true` in the manifest, there can be several, each with
its settings, in **Settings > Printers**. If a printer knows what is in its heads, give it in `PrinterState.loaded`: the spools of
a print are then found without a doubt ([ADR 0031](../adr/0031-spools-of-a-print.md)). Never read the number of a spool there.
If it can stop one object and go on with the others, say which ones in `PrinterState.left_out`, by the names that the G-code gives them
([ADR 0038](../adr/0038-what-failed-on-a-plate.md)).

A printer that remembers its jobs answers `finished` from its own list. Otherwise, remember those that you see end, and give `None` in
`Finished.ended_at` for one that ended while nobody looked: people type the date. If the file on the printer is not the one of the
project, but holds the pictures that the slicer drew or the MD5 of its G-code, give them in `Job.traces`. It may come a moment after the name.

**A new kind of question** is a new class in `contract.py`, and a change in what asks it. Open an issue first.

## Before the pull request

- Tests against a pretend server, like
  [`test_spoolman.py`](../../backend/tests/integrations/test_spoolman.py) and
  [`spoolman.py`](../../backend/tests/integrations/spoolman.py) next to it: what works, and what happens when it answers
  something else, refuses, or does not answer.
- Texts in English and in French. `python scripts/validate_i18n.py` compares them.
- A line in the table [Sent elsewhere](../PRIVACY.md#sent-elsewhere) that says what leaves, and when.
- A section in [Integrations](../integrations.md), and a line in `CHANGELOG.md`.
- The version of the other side that you tried it with.
