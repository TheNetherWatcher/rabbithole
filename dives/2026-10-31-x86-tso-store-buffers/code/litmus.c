// SB (store buffering) and MP (message passing) litmus tests.
// Build: cc -O2 -pthread litmus.c -o sb            (native)
//        cc -O2 -pthread -arch x86_64 litmus.c -o sb_x86   (Apple Silicon: runs under Rosetta, TSO mode)
// Run:   ./sb sb 2000000      ./sb sb-fence 2000000      ./sb mp 2000000
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// x and y on separate 128-byte lines so their cache traffic is independent
static _Alignas(128) _Atomic int x;
static _Alignas(128) _Atomic int y;
static _Alignas(128) _Atomic int r1, r2;
static _Atomic int go, done;
static long iters;
static int mode; // 0 = sb, 1 = sb-fence, 2 = mp

#define RLX memory_order_relaxed

static void *t0(void *a) {
  for (long i = 1; i <= iters; i++) {
    while (atomic_load(&go) != i) ;               // wait for round i
    if (mode == 2) {                              // MP writer: data then flag
      atomic_store_explicit(&x, 1, RLX);
      atomic_store_explicit(&y, 1, RLX);
    } else {                                      // SB thread 0
      atomic_store_explicit(&x, 1, RLX);
      if (mode == 1) atomic_thread_fence(memory_order_seq_cst);
      atomic_store_explicit(&r1, atomic_load_explicit(&y, RLX), RLX);
    }
    atomic_fetch_add(&done, 1);
  }
  return a;
}

static void *t1(void *a) {
  for (long i = 1; i <= iters; i++) {
    while (atomic_load(&go) != i) ;
    if (mode == 2) {                              // MP reader: flag then data
      int f = atomic_load_explicit(&y, RLX);
      int d = atomic_load_explicit(&x, RLX);
      atomic_store_explicit(&r1, f, RLX);
      atomic_store_explicit(&r2, d, RLX);
    } else {                                      // SB thread 1
      atomic_store_explicit(&y, 1, RLX);
      if (mode == 1) atomic_thread_fence(memory_order_seq_cst);
      atomic_store_explicit(&r2, atomic_load_explicit(&x, RLX), RLX);
    }
    atomic_fetch_add(&done, 1);
  }
  return a;
}

int main(int argc, char **argv) {
  const char *m = argc > 1 ? argv[1] : "sb";
  iters = argc > 2 ? atol(argv[2]) : 1000000;
  mode = !strcmp(m, "sb-fence") ? 1 : !strcmp(m, "mp") ? 2 : 0;
  pthread_t a, b;
  pthread_create(&a, 0, t0, 0);
  pthread_create(&b, 0, t1, 0);
  long weird = 0;
  for (long i = 1; i <= iters; i++) {
    atomic_store(&x, 0); atomic_store(&y, 0); atomic_store(&done, 0);
    atomic_store(&go, i);                          // release both threads
    while (atomic_load(&done) != 2) ;
    int v1 = atomic_load(&r1), v2 = atomic_load(&r2);
    // SB weird outcome: both loads saw 0. MP weird outcome: saw flag=1 but data=0.
    if (mode == 2 ? (v1 == 1 && v2 == 0) : (v1 == 0 && v2 == 0)) weird++;
  }
  pthread_join(a, 0); pthread_join(b, 0);
  printf("%-8s %ld / %ld runs showed the forbidden-under-SC outcome (%.4f%%)\n",
         m, weird, iters, 100.0 * weird / iters);
  return 0;
}
