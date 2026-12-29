cmake_minimum_required(VERSION 3.25)
project(TanghalDeckNativeVST3 LANGUAGES C CXX)

if(NOT WIN32)
    message(FATAL_ERROR "The TanghalDeck native VST3 host is currently Windows-only.")
endif()

if(NOT DEFINED VST3_SDK_ROOT)
    message(FATAL_ERROR
        "Set VST3_SDK_ROOT to a recursively-cloned Steinberg vst3sdk directory.")
endif()

# Normalize Windows backslashes before using the path in CMake source arguments.
file(TO_CMAKE_PATH "${VST3_SDK_ROOT}" VST3_SDK_ROOT_NORMALIZED)

if(NOT EXISTS "${VST3_SDK_ROOT_NORMALIZED}/CMakeLists.txt")
    message(FATAL_ERROR
        "VST3_SDK_ROOT does not point to a valid Steinberg vst3sdk directory: ${VST3_SDK_ROOT_NORMALIZED}")
endif()

# Build only the SDK libraries needed by our host. The SDK's example plug-ins,
# hosting examples, and VSTGUI are not required by this project.
set(SMTG_ENABLE_VST3_PLUGIN_EXAMPLES OFF CACHE BOOL "" FORCE)
set(SMTG_ENABLE_VST3_HOSTING_EXAMPLES OFF CACHE BOOL "" FORCE)
set(SMTG_ENABLE_VSTGUI_SUPPORT OFF CACHE BOOL "" FORCE)

add_subdirectory("${VST3_SDK_ROOT_NORMALIZED}" "${CMAKE_BINARY_DIR}/steinberg-vst3sdk")

# Compile the IPC server as a separate target so the build log and linker
# explicitly include its implementation rather than relying on a source-list
# entry in the executable target.
add_library(tanghaldeck_vst3_ipc STATIC
    src/ipc_server.cpp
    # MemoryStream (plugin state) is not part of the SDK libraries.
    "${VST3_SDK_ROOT_NORMALIZED}/public.sdk/source/common/memorystream.cpp"
)
target_compile_features(tanghaldeck_vst3_ipc PRIVATE cxx_std_17)
target_link_libraries(tanghaldeck_vst3_ipc
    PUBLIC sdk sdk_hosting sdk_common base pluginterfaces
)

add_executable(tanghaldeck_vst3_host
    src/main.cpp
    # Steinberg's sample AudioHost compiles this hosting helper directly.
    "${VST3_SDK_ROOT_NORMALIZED}/public.sdk/source/vst/hosting/plugprovider.cpp"
    # The Windows dynamic-module loader is compiled by SDK sample hosts.
    "${VST3_SDK_ROOT_NORMALIZED}/public.sdk/source/vst/hosting/module_win32.cpp"
)

target_compile_features(tanghaldeck_vst3_host PRIVATE cxx_std_17)
target_link_libraries(tanghaldeck_vst3_host PRIVATE
    tanghaldeck_vst3_ipc sdk sdk_hosting sdk_common base pluginterfaces
)

if(MSVC)
    target_compile_options(tanghaldeck_vst3_host PRIVATE /W4 /permissive-)
endif()

set_target_properties(tanghaldeck_vst3_host PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
)
