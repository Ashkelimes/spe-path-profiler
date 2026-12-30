/* spe_rt.h - instrumentation probe (Idea 1: source-level instrumentation, GCC/Clang).
 *
 * instrument.py inserts   SPE_PROBE();   as the first statement of every function.
 * The probe declares a guard variable whose cleanup attribute runs spe_leave() when the
 * function returns - through ANY return statement - so entry and exit are always paired.
 */
#ifndef SPE_RT_H
#define SPE_RT_H
typedef struct { char unused; } spe_guard_t;
void spe_enter(int *fid, const char *name);
void spe_leave(spe_guard_t *g);
#define SPE_PROBE()                                                              \
    static int _spe_fid = -1;                                                    \
    spe_guard_t _spe_guard __attribute__((cleanup(spe_leave), unused));          \
    spe_enter(&_spe_fid, __func__)
#endif
