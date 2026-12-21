#!/usr/bin/env bash
# Install Ubuntu/Debian host dependencies for building and verifying
# ImmortalWrt 25.12 (with kernel BTF + DTB/FIT inspection) for Cudy TR3600 v1.
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq \
	build-essential \
	clang \
	cpio \
	curl \
	device-tree-compiler \
	dwarves \
	file \
	flex \
	bison \
	gawk \
	gettext \
	git \
	libelf-dev \
	libncurses-dev \
	libssl-dev \
	llvm \
	python3 \
	python3-setuptools \
	rsync \
	swig \
	u-boot-tools \
	unzip \
	wget \
	xz-utils \
	zlib1g-dev \
	zstd
