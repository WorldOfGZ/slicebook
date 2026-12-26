# Integrations

What Slicebook can work with. Nothing is on by default, nothing is needed, and each one only talks to the address
that you give it. An administrator switches them on, without a restart.

The server asks, not your browser. What it talks to does not have to be reachable from the Internet, even if
Slicebook is.

![The integrations, with Spoolman and Cost switched on](images/settings-integrations.webp)

## Spoolman

[Spoolman](https://github.com/Donkie/Spoolman) knows your spools. With it, you choose a spool when you write a print
down, and the **Filament** page shows them all.

1. Open **Settings > Integrations**, then **Set up** next to Spoolman.
2. In **Address**, give the one that you open in your browser, for example `http://192.168.1.10:7912`.
3. Choose **Save and switch on**. The page says how many spools were found.

- **From a container, `localhost` is the container itself.** Use the address of the machine, or the name of the
  container if both are in the same Docker network, such as `http://spoolman:8000`.
- **Username** and **Password** are for a proxy that would guard it. Spoolman itself has no accounts.
- **Address for the browser** is only needed if your browser finds Spoolman elsewhere than the server does.
- **Slicebook only reads Spoolman, and never changes anything there.** A print says which spools it used, but not what is left
  on them: a file knows nothing of a purge by hand, nor of a filament that was cut. Spools are added and corrected in Spoolman.

### Colours and finishes

Slicebook draws your spools with what Spoolman says of their filament:

- **Several colours**: choose **Multi** for the colour of the filament in Spoolman, then add each of them. **Longitudinal** is for a
  colour that changes along the filament, **Coextruded** for colours that run side by side.
- **The finish** comes from the catalogue of Spoolman, for the filaments that you added from there. Otherwise, Slicebook reads it in the
  name or the material: silk, matte, translucent, transparent, clear, glow, marble, sparkle or glitter. A filament called
  "Silk Rainbow" needs nothing more.

A change shows the next time that you open the **Filament** page. The prints that are written down already keep the look that their
spool had.

Another manager of spools? If it has an API, it can be [added](dev/integrations.md).

## Cost

Works out what a sliced file and a print cost you, and what to sell them for, on your server. In
**Settings > Integrations**, set up Cost. What stays at zero does not count.

![The settings of Cost: what a print costs on two columns, the sale on the third one, with an example](images/cost-settings.webp)

| Setting | What it is |
| --- | --- |
| **Currency** | Its three letters, such as EUR, USD or CHF. EUR at first. Amounts are never converted, and prints written down before keep theirs |
| **Kilogram of filament** | Your usual price, for materials that have [no price of their own](#what-each-filament-costs). 20 at first |
| **Average power, in watts** and **Price of a kWh** | The electricity, for as long as the file says. [Each printer](#what-each-printer-costs) may have its own power |
| **Preparation, in minutes** and **Your hourly rate** | Your time, for each plate. With 10 minutes at 15 an hour, it costs 2.50 |
| **Wear, for an hour** | The price of a printer divided by the hours that you expect from it, for those that do not have [their own](#what-each-printer-costs) |
| **Failed prints, in %** | What failed prints cost is shared among the others. At 10 %, nine prints pay for ten |
| **Margin, in % of the price** | A part of the price, not of the cost: at 50 %, what costs 10 sells for 20 |
| **Tax, in %** | Added to the price, margin included |

- You do not sell? Leave the margin and the tax at zero: nothing speaks of a price.
- From 10 prints written down, the settings say how many of them failed. **Use it** takes that share, and nothing does it for
  you.
- The example follows what you type, with the last sliced file. Nothing is saved before **Save**.

Costs are shown in the details of a sliced file, on the page of a project and on prints.

### What each filament costs

A file with four filaments has four prices. For each one, Slicebook takes the first of these that it knows:

1. In Spoolman, the spool of the same material whose colour is almost the same. When none is close enough, the next line applies.
2. What your other spools of that material usually cost.
3. The price that you typed for it, under **Price of a kilogram, by material**. The materials of your sliced files are there
   by themselves. Those that Spoolman prices have nothing to fill in.
4. **Kilogram of filament**, your usual price.

**See the details**, next to the cost of a file, or a click on the cost of a print, has a line for each filament and says which price it took.

- A spool at zero in Spoolman is not free: it is a price that nobody typed. Slicebook counts the price of its filament instead,
  and warns you. Correct it in Spoolman.
- A price goes with its weight: a spool of 500 g bought for 15 makes 30 a kilogram. If a kilogram looks too expensive, look
  at the weight of the spool in Spoolman.
- A price that you change in Spoolman shows up here within a minute or so. Prints that are written down keep the cost of
  their day.

## Printers

Printers have their own page, **Settings > Printers**, since you can have several. Those of Bambu Lab and those that run Klipper
can be read. Choose **Add a printer**, then its **Kind**, and give the name that you want.

![A printer that works, in the settings](images/settings-printers.webp)

Slicebook only reads. [Prints](printing.md#printers) says what it does with it. Installed away from home, it cannot reach a printer at
home, unless a private network links them.

### Bambu Lab

1. On the screen of the printer, open the settings, then the page of the LAN mode. It shows an address and an access code. If there is no
   code, or only zeros, switch LAN mode on for a moment, then off again: the code stays.
2. In **Address**, give the one of the printer, for example `192.168.1.20`.
3. In **Access code**, give the code.

- **LAN mode and developer mode can stay off.** The application on your phone and the cloud of Bambu Lab keep working next to Slicebook,
  which uses neither.
- Slicebook finds the project by the pictures of its plate. Keep in Slicebook the 3MF that you print, saved by Bambu Studio or OrcaSlicer
  after you placed the objects.
- The printer keeps no list of its prints. Slicebook knows those that it saw. If it was off when one ended, it proposes the last one, and
  asks you for the date.
- **Tried with** an A1 mini, firmware 01.09, without an AMS. Other models speak the same way, and nobody tried them. With an AMS, the
  prints are followed, but Slicebook does not say which spools it holds. [Tell us](https://github.com/WorldOfGZ/slicebook/issues/new/choose) how yours does.

### Klipper

1. In **Address**, give the one of the printer on your network with the port of Moonraker, for example
   `http://192.168.1.20:7125`.
2. **API key** is only needed if Moonraker asks for one.

- Access is refused? Moonraker only answers to the addresses that it trusts. Add the network of Slicebook to
  `trusted_clients` in `moonraker.conf`, or give an API key.
- On a Snapmaker U1, it works as it comes.

### What each printer costs

With Cost switched on, **Settings > Printers** says what an hour of each printer costs, wear and electricity. The printers
that your sliced files name are there too, linked or not: **Set up** gives them their prices.

![A printer and what it costs: its price, its upkeep, the hours expected from it, its power, and what an hour comes to](images/printer-costs.webp)

| Field | What it is |
| --- | --- |
| **Purchase price** and **Upkeep** | What you spend on it for its whole life: the printer, then nozzles, plates, belts |
| **Hours you expect** | How long it should last. The two sums are shared among these hours |
| **Average power, in watts** | Its own, with the price of a kWh of the settings of Cost |
| **In your files, it is called** | The name that the slicer gives it, when yours is not the same |

- What you leave empty is as in the settings of Cost. Zero is a price: a printer that was given wears out for nothing.
- A sliced file costs what the printer that it names does, and a print what the printer that you wrote down does.
- For its prices, a printer needs no address: choose **Not linked**. Slicebook does not read it, and the home page does not
  show it.

## When it does not work

The settings say why, next to the integration. [Messages](messages.md#integrations-and-printers) has every one of them, and these are the most common:

| Message | What to do |
| --- | --- |
| Nothing answers at this address | Check the address and the port, from the server and not from your computer |
| Access is refused | Check the username, the password, the key or the access code. A Bambu Lab printer gives itself another code when someone asks for it on its screen |
| It answers, but the printer is not ready | Switch the printer on, and wait for Klipper |
| This is not the expected answer | Something else answers there: check the port, or the kind of printer |
| Another printer answers at this address | For Bambu Lab: the printer there is not the one that took the access code, and it did not get it. Give the new address of yours. If you replaced it, or its main board, type the code again |
| The saved settings do not fit any more | Save them again |

Passwords and keys are encrypted, never shown again, and forgotten when you change the address: type them again. The access code of a
Bambu Lab printer stays: Slicebook only gives it to the printer that took it the first time, which proves who it is. To give it to
another one, type it again.
