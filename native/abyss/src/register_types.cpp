#include <gdextension_interface.h>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>

#include "abyss_stream.h"

using namespace godot;

static void initialize_abyss(ModuleInitializationLevel level) {
    if (level != MODULE_INITIALIZATION_LEVEL_SCENE) return;
    GDREGISTER_CLASS(AbyssStream);
    GDREGISTER_INTERNAL_CLASS(AbyssStreamPlayback);
}

static void uninitialize_abyss(ModuleInitializationLevel) {}

extern "C" GDExtensionBool GDE_EXPORT abyss_library_init(GDExtensionInterfaceGetProcAddress p_get_proc_address,
        GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
    GDExtensionBinding::InitObject init(p_get_proc_address, p_library, r_initialization);
    init.register_initializer(initialize_abyss);
    init.register_terminator(uninitialize_abyss);
    init.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
    return init.init();
}
