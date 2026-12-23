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
- Slicebook sends the number of a spool and a weight, and nothing else. Spools are added and corrected in Spoolman.

Another manager of spools? If it has an API, it can be [added](dev/integrations.md).

## Cost

Works out what a sliced file and a print cost you, and what to sell them for, on your server. In
**Settings > Integrations**, set up Cost. What stays at zero does not count.

![The settings of Cost: what a print costs on two columns, the sale on the third one, with an example](images/cost-settings.webp)

| Setting | What it is |
| --- | --- |
| **Kilogram of filament** | Your usual price. If a spool of Spoolman has a price, that one is used |
| **Average power, in watts** and **Price of a kWh** | The electricity, for as long as the file says |
| **Preparation, in minutes** and **An hour of your work** | Your time, for each plate |
| **Wear, for an hour** | The price of the printer divided by the hours that you expect from it |
| **Failed prints, in %** | What failed prints cost is shared among the others. At 10 %, nine prints pay for ten |
| **Margin, in % of the price** | A part of the price, not of the cost: at 50 %, what costs 10 sells for 20 |
| **Tax, in %** | Added to the price, margin included |

- You do not sell? Leave the margin and the tax at zero: nothing speaks of a price.
- From 10 prints written down, the settings say how many of them failed. **Use it** takes that share, and nothing does it for
  you.
- The example follows what you type, with the last sliced file. Nothing is saved before **Save**.

Costs are shown in the details of a sliced file, on the page of a project and on prints.

## Printers

Klipper printers have their own page, **Settings > Printers**, since you can have several.

1. Choose **Add a printer**, and give the name that you want.
2. In **Address**, give the one of the printer on your network with the port of Moonraker, for example
   `http://192.168.1.20:7125`.
3. **API key** is only needed if Moonraker asks for one.

![A printer that works, in the settings](images/settings-printers.webp)

- Access is refused? Moonraker only answers to the addresses that it trusts. Add the network of Slicebook to
  `trusted_clients` in `moonraker.conf`, or give an API key.
- On a Snapmaker U1, it works as it comes.
- Slicebook only reads. [Prints](printing.md#printers) says what it does with it.

Slicebook installed away from home cannot reach a printer at home, unless a private network links them.

## When it does not work

The settings say why, next to the integration.

| Message | What to do |
| --- | --- |
| Nothing answers at this address | Check the address and the port, from the server and not from your computer |
| Access is refused | Check the username, the password or the key |
| It answers, but the printer is not ready | Switch the printer on, and wait for Klipper |
| This is not the expected answer | Something else answers there: check the port |
| The saved settings do not fit any more | Save them again |

Passwords and keys are encrypted, never shown again, and forgotten when you change the address: type them again.
