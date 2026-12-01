PKG_VERSION_FILE:=$(dir $(abspath $(lastword $(MAKEFILE_LIST))))VERSION
PKG_VERSION:=$(strip $(shell sed -E 's/-rc\./_rc/' "$(PKG_VERSION_FILE)"))
