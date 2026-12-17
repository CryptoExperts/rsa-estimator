export CC=/usr/bin/clang-22
export CXX=/usr/bin/clang++-22

FLAGS_SIZE="-DSIZEOF_P_R_VALUES=8 -DSIZEOF_INDEX=8"
# Target the AVX-512 baseline shared by grvingt and grdix, independent of the builder.
CFLAGS="-O3 -march=x86-64-v4 -DNDEBUG"
CXXFLAGS="-O3 -march=x86-64-v4 -DNDEBUG"
