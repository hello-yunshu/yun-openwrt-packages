PKG_MAKEFILE_DIR:=$(dir $(abspath $(lastword $(MAKEFILE_LIST))))
include $(TOPDIR)/rules.mk

PKG_NAME:=include-pkg
include $(PKG_MAKEFILE_DIR)package-version.mk
PKG_RELEASE:=1

include $(INCLUDE_DIR)/package.mk
