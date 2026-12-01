PKG_VERSION_FILE:=$(dir $(abspath $(lastword $(MAKEFILE_LIST))))VERSION.txt
PKG_VERSION:=$(strip $(shell cat "$(PKG_VERSION_FILE)"))
