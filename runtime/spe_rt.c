/*
 * spe_rt.c - runtime library of the instrumentation (Idea 1).
 *
 * On every function entry/exit it
 *   1. appends a line to the EVENT LOG   (start f / end f, caller, depth, timestamp),
 *   2. updates a CALLING-CONTEXT TREE (CCT): one node per distinct call path, holding
 *      call count, inclusive time and exclusive time (inclusive minus children).
 * At program exit it writes, into $SPE_OUT_DIR (default ./spe_out):
 *   event_log.txt      who called whom, in order            (skipped when SPE_EVENTLOG=0)
 *   path_profile.txt   "id  main calls f1 calls square  freq" - root->leaf paths, 0 = never run
 *   cct.txt            the calling-context tree with count / inclusive / exclusive time
 *   call_edges.txt     caller callee frequency
 *   function_times.txt per-function calls / inclusive / exclusive time
 * Recursion is out of scope: the shadow stack is bounded and a too-deep (recursive)
 * run stops with a clear message instead of crashing.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/stat.h>
#include "spe_rt.h"

#define MAX_FUNCS 4096
#define MAX_DEPTH 2048

extern const char *const spe_static_paths[] __attribute__((weak));

typedef struct node {
    int fid; struct node *child, *sibling, *parent;
    unsigned long count; long long incl, excl;
} node_t;
typedef struct { node_t *node; long long t0, child_ns; } frame_t;

static const char *fname[MAX_FUNCS];
static int nfunc, top = -1, ready, finished, ev_on = 1;
static frame_t stack[MAX_DEPTH];
static node_t root;                       /* virtual root above main */
static FILE *evlog;
static char outdir[512] = "spe_out";
static long long t_base;

static long long now_ns(void)
{
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}
static void finish(void);

static void init(void)
{
    const char *d = getenv("SPE_OUT_DIR"), *e = getenv("SPE_EVENTLOG");
    if (d && *d) snprintf(outdir, sizeof outdir, "%s", d);
    if (e && e[0] == '0') ev_on = 0;
    mkdir(outdir, 0777);
    if (ev_on) {
        char p[600]; snprintf(p, sizeof p, "%s/event_log.txt", outdir);
        evlog = fopen(p, "w");
        if (!evlog) ev_on = 0;
        else {
            static char buf[1 << 16]; setvbuf(evlog, buf, _IOFBF, sizeof buf);
            fprintf(evlog, "# event\tfunction\tcaller\tdepth\ttime_ns\tduration_ns\n");
        }
    }
    t_base = now_ns(); ready = 1; atexit(finish);
}

static int reg(const char *name)
{
    for (int i = 0; i < nfunc; i++) if (!strcmp(fname[i], name)) return i;
    if (nfunc >= MAX_FUNCS) { fprintf(stderr, "spe: too many functions\n"); exit(2); }
    fname[nfunc] = name; return nfunc++;
}

void spe_enter(int *fid, const char *name)
{
    if (!ready) init();
    if (*fid < 0) *fid = reg(name);
    if (top + 1 >= MAX_DEPTH) {
        fprintf(stderr, "spe: call depth > %d (recursion is not supported) - stopping\n", MAX_DEPTH);
        finish(); _exit(2);
    }
    node_t *parent = top >= 0 ? stack[top].node : &root, *n;
    for (n = parent->child; n && n->fid != *fid; n = n->sibling) ;
    if (!n) {
        n = calloc(1, sizeof *n); n->fid = *fid; n->parent = parent;
        n->sibling = parent->child; parent->child = n;     /* newest first; sorted on output */
    }
    n->count++;
    long long t = now_ns();
    top++; stack[top].node = n; stack[top].t0 = t; stack[top].child_ns = 0;
    if (ev_on)
        fprintf(evlog, "start\t%s\t%s\t%d\t%lld\t-\n", name,
                parent == &root ? "-" : fname[parent->fid], top, t - t_base);
}

void spe_leave(spe_guard_t *g)
{
    (void)g;
    if (top < 0) return;
    frame_t *f = &stack[top];
    long long t = now_ns(), dur = t - f->t0;
    f->node->incl += dur; f->node->excl += dur - f->child_ns;
    if (top > 0) stack[top - 1].child_ns += dur;
    if (ev_on)
        fprintf(evlog, "end\t%s\t%s\t%d\t%lld\t%lld\n", fname[f->node->fid],
                f->node->parent == &root ? "-" : fname[f->node->parent->fid], top, t - t_base, dur);
    top--;
}

/* ---------------------------------------------------------------- output */
static int ncmp(const void *a, const void *b)
{ return strcmp(fname[(*(node_t *const *)a)->fid], fname[(*(node_t *const *)b)->fid]); }

static int kids(node_t *p, node_t **out)      /* children sorted by name */
{ int k = 0; for (node_t *c = p->child; c; c = c->sibling) out[k++] = c; qsort(out, k, sizeof *out, ncmp); return k; }

static void path_str(node_t *n, char *buf, const char *sep)
{
    if (n->parent && n->parent != &root) { path_str(n->parent, buf, sep); strcat(buf, sep); }
    strcat(buf, fname[n->fid]);
}
static node_t *walk(const char *path)           /* "main>f1>square" -> CCT node */
{
    char tmp[1024]; snprintf(tmp, sizeof tmp, "%s", path);
    node_t *cur = &root;
    for (char *s = strtok(tmp, ">"); s && cur; s = strtok(NULL, ">")) {
        node_t *n;
        for (n = cur->child; n && strcmp(fname[n->fid], s); n = n->sibling) ;
        cur = n;
    }
    return cur == &root ? NULL : cur;
}
static FILE *openout(const char *name)
{ char p[600]; snprintf(p, sizeof p, "%s/%s", outdir, name); return fopen(p, "w"); }

static void dump_cct(FILE *f, node_t *n, int depth)
{
    node_t *k[MAX_FUNCS]; int c = kids(n, k);
    for (int i = 0; i < c; i++) {
        fprintf(f, "%*s%-*s calls=%-8lu inclusive_us=%-12.3f exclusive_us=%.3f\n", depth * 2, "",
                22 - depth * 2 > 4 ? 22 - depth * 2 : 4, fname[k[i]->fid], k[i]->count,
                k[i]->incl / 1e3, k[i]->excl / 1e3);
        dump_cct(f, k[i], depth + 1);
    }
}
typedef struct { int a, b; unsigned long n; } edge_t;
static edge_t edges[MAX_FUNCS * 4]; static int nedge;
static struct { unsigned long calls; long long incl, excl; } ft[MAX_FUNCS];
static void collect(node_t *p)
{
    for (node_t *c = p->child; c; c = c->sibling) {
        ft[c->fid].calls += c->count; ft[c->fid].incl += c->incl; ft[c->fid].excl += c->excl;
        if (p != &root) {
            int i; for (i = 0; i < nedge && !(edges[i].a == p->fid && edges[i].b == c->fid); i++) ;
            if (i == nedge && nedge < MAX_FUNCS * 4) { edges[i].a = p->fid; edges[i].b = c->fid; nedge++; }
            if (i < nedge) edges[i].n += c->count;
        }
        collect(c);
    }
}
static int in_static(const char *path)
{
    if (!spe_static_paths) return 0;
    for (int i = 0; spe_static_paths[i]; i++) if (!strcmp(spe_static_paths[i], path)) return 1;
    return 0;
}
static int extra_id;
static void dyn_leaves(FILE *f, node_t *p)
{
    for (node_t *c = p->child; c; c = c->sibling) {
        if (!c->child) {
            char s[1024] = "", t[1024] = ""; path_str(c, s, ">"); path_str(c, t, " calls ");
            if (!in_static(s)) fprintf(f, "%d  %s  %lu   (not in the static call graph)\n", extra_id++, t, c->count);
        } else dyn_leaves(f, c);
    }
}

static void finish(void)
{
    if (finished || !ready) return;
    finished = 1;
    while (top >= 0) spe_leave(0);              /* exit() inside a function: close open frames */
    if (evlog) { fclose(evlog); evlog = 0; }
    collect(&root);

    FILE *f = openout("path_profile.txt");
    if (f) {
        fprintf(f, "# path profile: id  <call path>  frequency   (frequency 0 = static path never executed)\n");
        int id = 0;
        for (int i = 0; spe_static_paths && spe_static_paths[i]; i++) {
            char tmp[1024], *s; snprintf(tmp, sizeof tmp, "%s", spe_static_paths[i]);
            char shown[1100] = ""; s = tmp;
            for (char *x = strtok(s, ">"); x; x = strtok(NULL, ">")) { if (*shown) strcat(shown, " calls "); strcat(shown, x); }
            node_t *n = walk(spe_static_paths[i]);
            fprintf(f, "%d  %s  %lu\n", id++, shown, n ? n->count : 0UL);
        }
        extra_id = id; dyn_leaves(f, &root); fclose(f);
    }
    if ((f = openout("cct.txt"))) {
        fprintf(f, "# calling-context tree: one line per distinct call path\n");
        dump_cct(f, &root, 0); fclose(f);
    }
    if ((f = openout("call_edges.txt"))) {
        fprintf(f, "# caller\tcallee\tfrequency\n");
        for (int i = 0; i < nedge; i++) fprintf(f, "%s\t%s\t%lu\n", fname[edges[i].a], fname[edges[i].b], edges[i].n);
        fclose(f);
    }
    if ((f = openout("function_times.txt"))) {
        fprintf(f, "# function\tcalls\tinclusive_us\texclusive_us\n");
        for (int i = 0; i < nfunc; i++)
            fprintf(f, "%s\t%lu\t%.3f\t%.3f\n", fname[i], ft[i].calls, ft[i].incl / 1e3, ft[i].excl / 1e3);
        fclose(f);
    }
}
