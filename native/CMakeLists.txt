cmake_minimum_required(VERSION 3.16)
project(genesis_mesh LANGUAGES CXX)
add_library(genesis_mesh SHARED mesh.cpp)
target_compile_features(genesis_mesh PRIVATE cxx_std_17)
# Single-config generators ignore --config Release; do not benchmark unoptimized kernels by accident.
if(NOT CMAKE_CONFIGURATION_TYPES AND NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

option(GENESIS_RUNTIME "Build the independent G2 runtime" OFF)
if(GENESIS_RUNTIME)
  add_subdirectory(runtime)
endif()
