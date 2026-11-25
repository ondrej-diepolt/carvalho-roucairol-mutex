# 5 nodes on 3 machines: this laptop and two VirtualBox VMs on the host-only network.
# Use it instead of nodes.conf.sh with:   export NODES_CONF=scripts/nodes.vm.conf.sh
SSH_USER=dsv            # nodes on other machines are started over ssh as this user, in tmux
LOCAL_IP=192.168.56.1   # this machine; its nodes are started directly
REMOTE_DIR=dsva         # where scripts/deploy.sh installed the project on the VMs
NODES=(
    "192.168.56.1 8001"     # laptop
    "192.168.56.101 8001"   # DSV_1
    "192.168.56.101 8002"   # DSV_1
    "192.168.56.103 8001"   # DSV_2
    "192.168.56.103 8002"   # DSV_2
)
