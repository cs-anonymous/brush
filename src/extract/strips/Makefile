DEPS := ../dep/usr
LIB := $(DEPS)/lib/x86_64-linux-gnu
CPPFLAGS := -I. -Isrc -I$(BRIDGE) -Iexternal -Iexternal/SketchConnectivity/3rdparty/span-lite/src -I$(DEPS)/include -I$(DEPS)/include/eigen3 -I/usr/include/eigen3 -include cstdint -include limits -include memory -include stdexcept -include algorithm -DSPDLOG_COMPILED_LIB -DFMT_SHARED -DNDEBUG
CXXFLAGS := -std=c++20 -O1 -fPIC -ffunction-sections -fdata-sections -fvisibility=hidden -fvisibility-inlines-hidden -w -MMD -MP
SRC := $(filter-out src/Main% stroke_strip_src/Fitting.cpp,$(wildcard src/*.cpp src/feature/*.cpp src/measure/Measurement.cpp src/solve/SolveLazy.cpp src/solve/SolveUtil.cpp src/classifier/*.cpp stroke_strip_src/*.cpp))
OBJS := $(SRC:.cpp=.o) bridge.o
../strip.so: $(OBJS)
	$(CXX) -shared -Wl,--gc-sections,-z,defs,--disable-new-dtags,-rpath,'$$ORIGIN/dep/usr/lib/x86_64-linux-gnu' -o $@ $^ -L$(LIB) -lspdlog -lfmt -ltbb
bridge.o: $(BRIDGE)/bridge.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@
-include $(OBJS:.o=.d)
