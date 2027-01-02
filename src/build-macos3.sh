#!/bin/bash
# ABOUT
# Build shell script for artisan macOS CI builds
#
# COPYRIGHT (C) 2010-2026 The artisan team represented by
#   Marko Luther <marko.luther@gmx.net> (maintainer) and all contributors
#
# LICENSE
# This program or module is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# MAINTAINER
# Marko Luther, 2026
#
# AUTHOR
# Dave Baxter, Marko Luther 2023

echo $PATH

#set -ex
set -e  # reduced logging
python3 -V

# check that we are running on Appveyor
if [ -z $APPVEYOR ]; then
    echo "This file is for use on Appveyor CI only."
    exit 1
fi

echo "************* build derived files **************"
./build-derived.sh macos  #generate the derived files
if [ $? -ne 0 ]; then echo "Failed in build-derived.sh"; exit $?; else (echo "** Finished build-derived.sh"); fi


# remove useless .c file from Python site-packages from local build setups
rm -f ${PYTHONPATH}/site-packages/fontTools/misc/bezierTools.c # 1.9MB

# distribution
rm -rf build dist
sleep .3 # sometimes it takes a little for dist to get really empty

#echo "************* py2app **************"
#python3 setup-macos3.py py2app 2>&1 | egrep -v '^(creating|copying file|byte-compiling|locate|ADD INFO|changefunc)'
#if [ ${PIPESTATUS[0]} -ne 0 ]; then echo "Failed in py2app"; exit 1; else (echo "** Finished py2app"); fi

echo "************* Sonofresco Bluetooth helper **************"
../tools/sonofresco/build.sh

echo "************* pyinstaller **************"
pyinstaller -y --log-level=INFO artisan-mac.spec

# Check that the packaged files are above an expected size
version=$(python3 -c "import artisanlib; print(artisanlib.__version__)")
basename="artisan-mac-$version"
echo "basename: $basename"
suffixes=".dmg" # array of suffixes to check
min_size=150000000
for suffix in $suffixes; do
    filename="$basename$suffix"
    size=$(($(du -k "$filename" | cut -f1) * 1024)) # returns kB so multiply by 1024 (du works on macOS)
    echo "$filename size: $size bytes"
    if [ "$size" -lt "$min_size" ]; then
        echo "$filename is smaller than minimum $min_size bytes"
        exit 1
    else
        echo "**** Success: $filename is larger than minimum $min_size bytes"
    fi
done
