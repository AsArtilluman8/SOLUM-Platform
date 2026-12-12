#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
work="$PWD/_work/xatlas-setup"
mkdir -p "$work"

fetch() {
    if [[ ! -s "$work/$1" ]]; then
        curl --fail --silent --show-error --location --retry 2 -o "$work/$1.part" "$2"
        mv "$work/$1.part" "$work/$1"
    fi
}

case "${1:-}" in
    ndk)
        ndk_root=android-ndk-r27c
        if [[ ! -f "$work/$ndk_root/.arm64-toolchain-ready" ]]; then
            fetch ndk.zip https://dl.google.com/android/repository/android-ndk-r27c-linux.zip
            # SHA-1 published in Google's Android SDK repository metadata.
            printf '%s  %s\n' 090e8083a715fdb1a3e402d0763c388abb03fb4e "$work/ndk.zip" | sha1sum --check
            # Extract only the official compiler, arm64 sysroot and CMake support for this check.
            llvm="$ndk_root/toolchains/llvm/prebuilt/linux-x86_64"
            unzip -oq "$work/ndk.zip" -d "$work" \
                "$ndk_root/source.properties" "$ndk_root/build/cmake/*" "$ndk_root/meta/*" \
                "$llvm/bin/clang" "$llvm/bin/clang++" "$llvm/bin/clang-18" \
                "$llvm/bin/ld.lld" "$llvm/bin/lld" "$llvm/bin/llvm-ar" "$llvm/bin/llvm-ranlib" \
                "$llvm/bin/llvm-strip" "$llvm/bin/llvm-nm" \
                "$llvm/lib/clang/18/include/*" "$llvm/lib/clang/18/lib/linux/*aarch64-android*" \
                "$llvm/sysroot/usr/include/*" "$llvm/sysroot/usr/lib/aarch64-linux-android/*"
            touch "$work/$ndk_root/.arm64-toolchain-ready"
        fi
        exit
        ;;
    host|manifold|android) ;;
    *) echo "Usage: $0 {ndk|host|manifold|android}" >&2; exit 2 ;;
esac

# Fresh CMake caches also work when the director copies the worktree without .git.
build=$(mktemp -d "$work/$1.XXXXXX")
if [[ "$1" != manifold ]]; then
    xatlas_revision=f700c7790aaa030e794b52ba7791a05c085faf0c
    fetch xatlas.tar.gz "https://codeload.github.com/jpcy/xatlas/tar.gz/$xatlas_revision"
    xatlas_args=(-DSOLUM_XATLAS_ARCHIVE="$work/xatlas.tar.gz")
fi
if [[ "$1" == host ]]; then
    cmake -G Ninja -S tools/creator_core -B "$build" -DCMAKE_BUILD_TYPE=Release "${xatlas_args[@]}"
    cmake --build "$build" --target check_xatlas check_anvil_uv_unwrap --parallel 3
    if ! ctest --test-dir "$build" --output-on-failure; then
        # Repeat the causes last: CI logs are often read from the tail.
        grep -h -E '^(FAILED |FAIL \()' "$build/Testing/Temporary/LastTest.log" || true
        exit 1
    fi
    exit
fi

ndk=$(realpath "${ANDROID_NDK_HOME:-$work/android-ndk-r27c}")
toolchain="$ndk/build/cmake/android.toolchain.cmake"
[[ -f "$toolchain" ]] || { echo "No NDK toolchain: $toolchain (run $0 ndk)" >&2; exit 1; }
android_args=(-DCMAKE_TOOLCHAIN_FILE="$toolchain" -DANDROID_ABI=arm64-v8a
    -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Debug -DCMAKE_CXX_FLAGS_DEBUG=-O0)

manifold_install="$work/manifold-arm64"
if [[ "$1" == manifold ]]; then
    # Use the same Manifold revision as the existing host check, compiled for the target ABI.
    revision=$(python3 -c 'import json; print(next(x["revision"] for x in json.load(open("tools/creator_core/anvil_finish_donors.json"))["donors"] if x["name"] == "Manifold"))')
    fetch manifold.tar.gz "https://codeload.github.com/elalish/manifold/tar.gz/$revision"
    printf '%s  %s\n' d475b97facd486a31cd235312cfc600a36d74f96e6c1556a399e0a1078b6f835 "$work/manifold.tar.gz" | sha256sum --check
    tar -xzf "$work/manifold.tar.gz" -C "$build"
    cmake -G Ninja -S "$build/manifold-$revision" -B "$build/manifold" "${android_args[@]}" \
        -DMANIFOLD_TEST=OFF -DMANIFOLD_CROSS_SECTION=OFF -DMANIFOLD_STRICT=OFF -DMANIFOLD_DOWNLOADS=OFF \
        -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DCMAKE_INSTALL_PREFIX="$manifold_install" -DCMAKE_INSTALL_LIBDIR=lib
    cmake --build "$build/manifold" --parallel 3
    cmake --install "$build/manifold"
    exit
fi

# Copy only portable headers; adding the entire host /usr/include is unsafe for cross-builds.
mkdir "$build/include"
cp -R /usr/include/rapidjson "$build/include/"
cmake -G Ninja -S tools/creator_core -B "$build/creator" "${android_args[@]}" "${xatlas_args[@]}" \
    -DSOLUM_RAPIDJSON_INCLUDE="$build/include" \
    -Dmanifold_DIR="$manifold_install/lib/cmake/manifold"
cmake --build "$build/creator" --target solum_creator_core --parallel 3
lib="$build/creator/packaging/arm64-v8a/libsolum_creator_core.so"
LC_ALL=C readelf -h "$lib" | tee "$build/elf-header.txt"
grep -Eq 'Type:[[:space:]]+DYN' "$build/elf-header.txt"
grep -Eq 'Machine:[[:space:]]+AArch64' "$build/elf-header.txt"
