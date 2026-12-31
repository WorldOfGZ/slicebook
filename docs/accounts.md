# Accounts

An account is a username and a password. Slicebook asks for no e-mail address, and sends no e-mail.

## Invite someone

In **Settings > People**, choose **Invite someone** and a role, then pass the link on yourself. It works once, for 7
days. The page that it opens says what is kept about whoever joins, and who runs the instance if you filled in **Who to contact** in
**Settings > Server**.

![The accounts of an instance, and their roles](images/settings-people.webp)

| Role | May |
| --- | --- |
| **Viewer** | Look at the projects shared with them |
| **Member** | Also create projects, and work on those shared with them |
| **Administrator** | See everything, manage accounts and settings |

A new member sees no project of the others. Each [project](projects.md#work-with-others) chooses its people.
[Who may do what](reference.md#who-may-do-what) has the whole list.

**Manage** changes a role, or disables an account: it then keeps what it has, but cannot get in. When an account is
deleted, its projects stay, in the hands of the administrators. The files that it did not sort yet are deleted with it: nobody
else could see them.

If you only want to show a project, a [public link](sharing.md) needs no account.

## Two-step sign-in

In **Settings > Account**, turn on **Two-step sign-in**: after your password, Slicebook asks for a code from an
application on your phone, such as Aegis, 2FAS or Google Authenticator. Do it if your instance is on the Internet.

Keep the 10 recovery codes somewhere other than your phone. Each one lets you in once without it.

Turning it on, or changing the application, signs your other browsers out: a session opened before with your password alone does
not stay. Your [API tokens](api.md) ask for no code and go on: withdraw those that you are not sure of.

## Forgotten password

On the server, this command shows a link to choose a new one. The sign-in page gives it too, under **Forgotten
password?**.

```bash
# Add a username at the end when there are several administrators, or for someone else
docker exec slicebook python -m slicebook new-password
```

For the other people of your instance, there is no need for the server: an administrator makes a **Link for a new
password**, from **Manage** in **Settings > People**. It works for a day.

After 5 wrong passwords, a username waits for 15 minutes. Browsers that are already signed in are not affected, and a new
password ends the wait.

### Lost phone

With two-step sign-in, a lost phone does not mean a lost account:

- Type one of your recovery codes in place of the code of the application. Ten of them were shown when you turned
  two-step sign-in on: keep them away from the phone, on paper or with your passwords. The account says how many are left.
- The codes are lost too? On the server:

  ```bash
  # Add a username at the end when there are several administrators, or for someone else
  docker exec slicebook python -m slicebook two-step-off
  ```

- For the other people of your instance, an administrator turns it off from **Manage**.

Whoever can run commands on the server can therefore get in: that is what makes you its owner.

## Stay signed in

When you sign in, **Stay signed in** decides what happens next:

| | Signed out |
| --- | --- |
| Off | As soon as Slicebook is closed: opening it again asks for the password. For a computer that others use |
| On | 30 days after your last visit, and after 90 days in any case. For your own phone or computer |

If the computer is switched off or the browser crashes without closing Slicebook, the server signs it out after an hour.

**Settings > Account > Signed-in browsers** lists them, and signs them out one by one. Slicebook only knows when each
one signed in and when it was last used: no name, no model, no address. If one is not yours, sign it out and change your
password.

Whatever you chose, your password is asked again before a token is made, someone is invited or gets access to a project,
a copy of the database is downloaded, your username or another account is changed, or the address and the proxies of the
server are, unless you typed it less than 15 minutes ago.

**Session closed: a key that was replaced was used again**, in the activity log, means that two browsers had the same
session: one of them had a copy of it. Sign in again, change your password, and look at your API tokens: they survive a new
password. A computer that was brought back to an earlier state, from a backup for example, does the same.

## Your data

**Settings > Account** gives you everything that the instance knows about you: your account, what you made in each project, and what the
activity log says about you. It also deletes your account, and says who runs the instance when an administrator wrote it.
[Privacy](PRIVACY.md#export-and-deletion) lists what is stored, why, and for how long.

Someone whose account is disabled may ask for their data too. In **Settings > People**, **Manage** then has **Download their data**: pass the
file on to them. The activity log keeps a trace of it.

Administrators have an activity log in **Settings > Activity**: sign-ins, changes to accounts and settings, and
copies of the database that were downloaded. It deletes itself after 90 days, or the time that you choose. What the
application itself does is elsewhere, in [the logs](troubleshooting.md), which name nobody.
