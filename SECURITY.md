# Security policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |
| < 0.1   | No        |

Only the latest release in a supported series receives fixes.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately
in one of two ways:

1. Use GitHub private vulnerability reporting: open the **Security** tab of
   https://github.com/Weekendwright/factfilm and choose **Report a
   vulnerability**.
2. Send an e-mail to helloweekendwright@gmail.com with the subject line
   "factfilm security".

Please include:

- The factfilm version (`factfilm --version`) and the output of
  `factfilm doctor --json`.
- Your operating system and Python version.
- A minimal spec or `factfilm.yaml` that reproduces the problem, and the exact
  command you ran.
- What you expected to happen and what happened instead.
- The impact as you understand it (for example: runs a program, reads a file
  outside the spec's folder, makes a network request).
- Whether you plan to publish the finding, and any deadline you need.

## What to expect

factfilm is maintained by volunteers. We will:

- acknowledge your report within 7 days;
- send a status update within 30 days, including whether we accept it as a
  vulnerability and a rough plan for a fix;
- release a fix as soon as we reasonably can and publish a GitHub security
  advisory with the release.

We follow coordinated disclosure. Please give us a reasonable time to ship a
fix before you publish details. If you want to be credited in the advisory and
the changelog, tell us how you would like to be named; otherwise we will not
name you.

## Scope

Specs and settings files can come from other people, so a spec must be safe to
build. In scope:

- a spec or a `factfilm.yaml` in the working folder that makes factfilm run a
  program or shell command;
- a spec or a `factfilm.yaml` that makes factfilm read files outside the
  spec's folder (for example through path traversal or symbolic links);
- a spec that makes a render load a resource from the network when it should
  not.

Out of scope:

- vulnerabilities in FFmpeg, Chrome, Node.js, or the speech models themselves.
  Please report those to the respective projects;
- problems that need you to run a command or install a package you did not
  inspect, or that need local access you already have;
- findings that depend on running factfilm with settings that deliberately
  turn off its safeguards.

If you are unsure whether something is in scope, report it anyway.
