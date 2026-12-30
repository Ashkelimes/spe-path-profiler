# Idea 1 - source instrumentation.  Needs: gcc (or clang), python3, make.   Run inside Linux/WSL.
CC     ?= gcc
CFLAGS ?= -O0 -g -Wall
SAMPLES = samples
BUILD   = build

all: $(BUILD)/sample1_orig $(BUILD)/sample1_instr $(BUILD)/sample2_orig $(BUILD)/sample2_instr

$(BUILD)/sample%_orig: $(SAMPLES)/sample%.c
	@mkdir -p $(BUILD); $(CC) $(CFLAGS) -o $@ $< -lm

# 1) instrument the source  2) compile it together with the runtime library
$(BUILD)/sample%_instr: $(SAMPLES)/sample%.c tool/instrument.py runtime/spe_rt.c runtime/spe_rt.h
	@mkdir -p $(BUILD)/src$*; python3 tool/instrument.py $< -o $(BUILD)/src$*
	$(CC) $(CFLAGS) -Iruntime -o $@ $(BUILD)/src$*/sample$*.c $(BUILD)/src$*/spe_static_paths.c runtime/spe_rt.c -lm

clean:
	rm -rf $(BUILD)
.PHONY: all clean
