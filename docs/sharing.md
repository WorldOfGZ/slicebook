# Sharing

A public link opens a project, or one version of a file, to whoever has it. No account, nothing to install, and
nothing stored on their device.

## Allow it once

Nobody can create a link until an administrator says yes: whoever runs an instance answers for what it publishes. Until then,
**Share** says so, and takes administrators to the right place: **Settings > Server**, then **Allow** next to **Public sharing**.

![The window that allows sharing: what it means, and who to contact](images/allow-sharing.webp)

**Who to contact (optional)** tells visitors who runs the site: a name, an address, what you want to give. It is shown on public pages, on
invitations and in every account, and can be changed at any time.

**Stop**, at the same place, stops all the links at once. They work again when you allow sharing again. Links made before Slicebook asked the
question, in 0.3 or earlier, go on working until you answer.

## Create a link

On the page of a project that you own, choose **Share**.

| Choice | What it does |
| --- | --- |
| **What is shared** | The whole project, with the [good version](projects.md#versions) of each file, or one version |
| **Also show notes, photos and links** | On by default. Turn it off to give the files alone |
| **Valid for** | 7 days, 30 days, 1 year, or no limit |
| **For whom?** | A reminder for you. Visitors never see it |
| **Password (optional)** | Send it by another way than the link |
| **Largest number of downloads** | The link then stops. It is a courtesy and not a protection: a visitor who sees the object already has it |

![The link, shown once](images/link.webp)

The link is shown once. If you lose it, create another one and withdraw the first.

**Settings > Public links** lists yours, says how many times each one served, and withdraws them. A link stops at
once when it is withdrawn, when the project is deleted, when who made it loses the project, or when sharing is stopped for everyone.

## What visitors see

The title, the description, the good version of each file, and the notes, photos and links if you left them. At the bottom of the page, who to
contact, if an administrator wrote it.

![The public page of a project](images/visitor.webp)

On a phone, they get the same page, with the object to turn with a finger.

They never see accounts, dates, comments of versions, other versions, prints, printers nor costs.

**Files are cleaned copies.** Slicers write a lot in them: the name of an account, folders of your computer, the
address and the key of your printer. A photo taken with a phone says where you live. The copies that visitors get do not have it, in 3MF,
G-code, STEP, STL, OBJ, JPEG, PNG and WebP. Your own file is not touched. Other formats, such as a PDF, cannot be cleaned: the window names them before you
create the link. The [full list](PRIVACY.md#what-is-removed-from-the-files-of-a-public-link) says what is removed.

What you wrote yourself is shown as it is. Read your notes and the names of your files again before you share.

A link that does not work any more looks exactly like one that never existed.

### Author and licence

Files are given without the name of their author, and many licences, such as CC BY, ask to name them. Write the
[author, the licence and the page](projects.md#author-and-licence) in the project: every link then shows them, also when it gives one file only.

The window that creates the link says when a file names an author and the project does not, and when the licence that you gave seems to keep the
files to yourself. It is up to you: nothing is refused.

## From home, for someone elsewhere

A link made on `http://192.168.1.20:8020` only opens on your network, and says so. To make links that work
everywhere, [put Slicebook behind HTTPS](proxy.md) and give its **Public address** in **Settings > Server**. Links then
start with it, wherever you make them.

Your proxy may let `/s/*` through and keep [everything else](proxy.md#your-own-sign-in-in-front) behind its own
sign-in.
