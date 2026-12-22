# Accounts

An account is a username and a password. Slicebook asks for no e-mail address, and sends no e-mail.

## Invite someone

In **Settings > People**, choose **Invite someone** and a role, then pass the link on yourself. It works once, for 7
days.

![The accounts of an instance, and their roles](images/settings-people.webp)

| Role | May |
| --- | --- |
| **Viewer** | Look at the projects shared with them |
| **Member** | Also create projects, and work on those shared with them |
| **Administrator** | See everything, manage accounts and settings |

A new member sees no project of the others. Each [project](projects.md#work-with-others) chooses its people.

**Manage** changes a role, or disables an account: it then keeps what it has, but cannot get in. When an account is
deleted, its projects stay, in the hands of the administrators.

If you only want to show a project, a [public link](sharing.md) needs no account.

## Two-step sign-in

In **Settings > Account**, turn on **Two-step sign-in**: after your password, Slicebook asks for a code from an
application on your phone, such as Aegis, 2FAS or Google Authenticator. Do it if your instance is on the Internet.

Keep the 10 recovery codes somewhere other than your phone. Each one lets you in once without it.

## Forgotten password

- An administrator makes a **Link for a new password**, from **Manage**. It works for a day.
- The only administrator is locked out? This command, on the server, shows a link. Open it after the address of your
  instance:

  ```bash
  docker exec slicebook python -m slicebook new-password <username>
  ```

  Add `--two-step-off` at the end if the phone is lost too.

After 5 wrong passwords, a username waits for 15 minutes. Browsers that are already signed in are not affected.

## Your data

**Settings > Account** gives you everything that the instance knows about you, and deletes your account.
[Privacy](PRIVACY.md) lists what is stored, why, and for how long.

Administrators have an activity log in **Settings > Activity**: sign-ins, and changes to accounts and settings. It
deletes itself after 90 days, or the time that you choose.
