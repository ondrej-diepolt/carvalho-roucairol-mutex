# Running on 3 machines: the laptop + 2 VirtualBox VMs

The presentation setup (requirement R13: at least 5 nodes on 3 machines). Section 1 is the
topology, section 2 what to do on the day, section 3 how the VMs were built – only needed when
a VM has to be rebuilt.

## 1. Topology

```
                  VirtualBox host-only network 192.168.56.0/24
   ┌───────────────────────────┬───────────────────────────────┬──────────────────────────┐
   │                           │                               │                          │
┌──┴──────────────────┐  ┌─────┴─────────────────────┐  ┌──────┴────────────────────┐
│ laptop (Windows)    │  │ DSV_1  (Debian 13)        │  │ DSV_2  (Debian 13)        │
│ 192.168.56.1        │  │ 192.168.56.101  dsvbox1   │  │ 192.168.56.103  dsvbox    │
│                     │  │                           │  │                           │
│ node 1  :8001       │  │ node 2  :8001             │  │ node 4  :8001             │
│                     │  │ node 3  :8002             │  │ node 5  :8002             │
│ scripts, curl, ssh ─┼──┼─> ssh dsv@ … tmux         │  │ ssh dsv@ … tmux           │
└─────────────────────┘  └───────────────────────────┘  └───────────────────────────┘
```

- **Logical topology: a complete graph.** Every node talks directly to every other node over
  HTTP (`POST /internal/message`), across machines and inside one machine alike. There is no
  central server; the laptop only runs the control scripts.
- The scripts on the laptop start the VM nodes over ssh, each in a tmux session `node_<port>`,
  and drive all nodes through their REST API with `curl`.
- Addresses are in [`scripts/nodes.vm.conf.sh`](../../scripts/nodes.vm.conf.sh).

## 2. On the day of the presentation

1. **Start both VMs** in VirtualBox (`DSV_1`, `DSV_2`). No need to log in – ssh is enough.
2. **Check that they are reachable** (Git Bash on the laptop):
   ```bash
   ssh dsv@192.168.56.101 hostname     # dsvbox1
   ssh dsv@192.168.56.103 hostname     # dsvbox
   ```
   No answer → see "Troubleshooting" below.
3. **Use the VM configuration** in this Git Bash window:
   ```bash
   cd ~/school/dsva-carvalho-roucairol
   export NODES_CONF=scripts/nodes.vm.conf.sh
   ```
4. **Only if the code changed** since the last deploy:
   ```bash
   scripts/deploy.sh dsv@192.168.56.101
   scripts/deploy.sh dsv@192.168.56.103
   ```
5. **Run the scenarios** (each starts 5 fresh nodes, ~30 s each):
   ```bash
   scripts/scenario_topology.sh kill
   scripts/scenario_cs_order.sh
   scripts/scenario_delay.sh
   scripts/scenario_kill.sh
   scripts/scenario_counter.sh
   ```
   Or start the nodes and drive them by hand:
   ```bash
   scripts/start_nodes.sh
   source scripts/common.sh
   show 1 2 3 4 5
   api 3 POST enter_cs
   ```
6. **Watch a VM node live** (in a second Git Bash window), detach with `Ctrl+B`, then `D`:
   ```bash
   ssh -t dsv@192.168.56.101 tmux attach -t node_8001
   ```
   Logs of VM nodes: `ssh dsv@192.168.56.101 cat dsva/logs/192.168.56.101_8001.log`, or
   `source scripts/common.sh; log_of 2`.
7. **At the end:** `scripts/stop_nodes.sh`, then shut the VMs down (VirtualBox: Počítač →
   Zavřít → Vypnout).

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ssh: connect … timed out` | The VM is not running, or it got another IP. Log in to the VM as `root`, run `ip -br addr`, look at `enp0s8`; if the address changed, update `scripts/nodes.vm.conf.sh`. |
| `node 2 did not join` | The VM nodes cannot reach node 1 on the laptop: the Windows firewall rule is missing (section 3.5). |
| `node … is already running` | Nodes from an earlier run: `scripts/stop_nodes.sh`. |
| A node does nothing / crashed | Look at its tmux window (step 6) or `dsva/logs/<ip>_<port>.console` on the VM. |
| `$'\r': command not found` on a VM | A script got Windows line endings; `.gitattributes` prevents this, re-run `scripts/deploy.sh`. |

## 3. How the VMs were built

### 3.1 The VM image

The course provides a VirtualBox image, `Deb13_amd64_DSV_6.0i` (Debian 13, hostname `dsvbox`,
2 GB RAM). `DSV_2` is a linked clone of it. The image comes with:

- two network cards: `enp0s3` = NAT (internet, `10.0.2.15`) and `enp0s8` = **host-only**
  (`192.168.56.x` from VirtualBox's DHCP) – the second one connects the VMs and the laptop;
- Python 3.13 with `venv`, `tmux`, a running ssh server;
- the accounts `root` (password from the course page) and `dsv`.

The login screen shows `user`, but that is only a placeholder – log in as `root`.

### 3.2 The `dsv` account

The nodes run as the normal user `dsv`, not as root. As `root` in the VM terminal:
```bash
passwd dsv          # choose a password; it is needed only once, for ssh-copy-id
```

### 3.3 ssh without a password

The laptop already has a key (`~/.ssh/id_ed25519`). Copy it to the VM once:
```bash
ssh-copy-id dsv@192.168.56.103
ssh dsv@192.168.56.103 hostname     # must answer without asking for a password
```
(No key yet? `ssh-keygen -t ed25519`, accept the defaults.)

### 3.4 The project on the VM

```bash
scripts/deploy.sh dsv@192.168.56.103
```
copies the project to `~/dsva` (without `.git`, `.venv`, logs) and installs it into
`~/dsva/.venv`. It needs internet on the VM (the NAT card) for `pip`.

### 3.5 Windows firewall

The VM nodes must be able to connect to node 1 on the laptop. In PowerShell **as
administrator**, allow the node ports, and only from the host-only network:
```powershell
New-NetFirewallRule -DisplayName "DSVA nodes" -Direction Inbound -Protocol TCP -LocalPort 8001-8010 -RemoteAddress 192.168.56.0/24 -Action Allow
```
Remove it after the course: `Remove-NetFirewallRule -DisplayName "DSVA nodes"`.
(Ping from a VM to the laptop still fails – the rule opens only these TCP ports.)

### 3.6 The second VM

`DSV_1` is a clone of the finished `DSV_2`, so it already has everything above:

1. Shut `DSV_2` down (`poweroff` as root).
2. VirtualBox: right-click `DSV_2` → Klonovat → name `DSV_1`, **Plný klon**, MAC address policy
   **Generate new MAC addresses for all network adapters**.
3. Start `DSV_1`, as root:
   ```bash
   hostnamectl set-hostname dsvbox1
   sed -i 's/dsvbox/dsvbox1/' /etc/hosts
   ip -br addr                  # enp0s8 got its own address: 192.168.56.101
   ```
   If it got the same address as `DSV_2`, give it a new machine ID and reboot:
   `rm /etc/machine-id && systemd-machine-id-setup && reboot`.
4. The laptop's key came with the clone: `ssh dsv@192.168.56.101 hostname` works at once.
