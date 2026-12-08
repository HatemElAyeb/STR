/* Native complement to the Python integration: pthreads, monitor and sem_t.
 * Build on Linux: cc -std=c11 -Wall -Wextra -Werror -pthread airport_posix.c -o airport_posix
 * The intentionally unsafe experiment uses a synchronized split transaction:
 * reads/commits are individually locked, but check+reserve is not atomic.
 * This reproduces a logical race WITHOUT an undefined C memory data race.
 */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t condition = PTHREAD_COND_INITIALIZER;
static int arrived = 0, occupied[2] = {0, 0}, claims[2];
static sem_t buses;
static int active = 0, peak = 0;

static void check(int rc, const char *what) {
    if (rc) { fprintf(stderr, "%s: error %d\n", what, rc); exit(EXIT_FAILURE); }
}
static double ms(struct timespec t) { return t.tv_sec*1000.0+t.tv_nsec/1e6; }
static void pause_ms(long delay) {
    struct timespec duration = {delay/1000, (delay%1000)*1000000L};
    while (nanosleep(&duration, &duration) == -1 && errno == EINTR) {}
}

static void *unsafe_reserve(void *argument) {
    int id = *(int *)argument;
    pthread_mutex_lock(&mutex);
    int free_gate = !occupied[0];
    if (++arrived == 2) pthread_cond_broadcast(&condition);
    while (arrived < 2) pthread_cond_wait(&condition, &mutex);
    pthread_mutex_unlock(&mutex);
    /* Both threads have observed the gate free before either commits. */
    pthread_mutex_lock(&mutex);
    if (free_gate) { occupied[0] = id+1; claims[id] = 15; }
    pthread_mutex_unlock(&mutex);
    return NULL;
}

static void *safe_reserve(void *argument) {
    int id = *(int *)argument;
    pthread_mutex_lock(&mutex);
    for (int gate=0; gate<2; gate++) {
        if (!occupied[gate]) { occupied[gate]=id+1; claims[id]=gate ? 18:15; break; }
    }
    pthread_mutex_unlock(&mutex);
    return NULL;
}

static void *transport(void *argument) {
    (void)argument;
    int rc;
    do { rc=sem_wait(&buses); } while (rc == -1 && errno == EINTR);
    if (rc == -1) { perror("sem_wait"); exit(EXIT_FAILURE); }
    pthread_mutex_lock(&mutex);
    if (++active > peak) peak=active;
    pthread_mutex_unlock(&mutex);
    pause_ms(5);
    pthread_mutex_lock(&mutex); --active; pthread_mutex_unlock(&mutex);
    if (sem_post(&buses)) { perror("sem_post"); exit(EXIT_FAILURE); }
    return NULL;
}

typedef struct { const char *name; int period_ms, iterations; double maximum; int misses; } task;
static void *periodic(void *argument) {
    task *t = argument;
    struct timespec release, start, finish;
    clock_gettime(CLOCK_MONOTONIC, &release);
    for (int i=0; i<t->iterations; ++i) {
        clock_gettime(CLOCK_MONOTONIC, &start);
        /* Short bounded monitor operation, standing in for sensor acquisition. */
        pthread_mutex_lock(&mutex);
        int value=occupied[0];
        pthread_mutex_unlock(&mutex);
        (void)value;
        clock_gettime(CLOCK_MONOTONIC, &finish);
        double response=ms(finish)-ms(release);
        if (response > t->maximum) t->maximum=response;
        if (response > t->period_ms) t->misses++;
        release.tv_nsec += t->period_ms*1000000L;
        release.tv_sec += release.tv_nsec/1000000000L;
        release.tv_nsec %= 1000000000L;
        int rc;
        do { rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&release,NULL); } while (rc==EINTR);
        check(rc,"clock_nanosleep");
    }
    return NULL;
}

int main(void) {
    int ids[2]={0,1}; pthread_t threads[8];
    for(int i=0;i<2;i++) check(pthread_create(&threads[i],NULL,unsafe_reserve,&ids[i]),"create");
    for(int i=0;i<2;i++) check(pthread_join(threads[i],NULL),"join");
    printf("unsafe_claims=%d,%d double_allocation=%s\n",claims[0],claims[1],claims[0]==claims[1]?"true":"false");
    if (claims[0]!=claims[1]) return EXIT_FAILURE;
    occupied[0]=occupied[1]=0; claims[0]=claims[1]=0;
    for(int i=0;i<2;i++) check(pthread_create(&threads[i],NULL,safe_reserve,&ids[i]),"create");
    for(int i=0;i<2;i++) check(pthread_join(threads[i],NULL),"join");
    printf("safe_claims=%d,%d double_allocation=%s\n",claims[0],claims[1],claims[0]==claims[1]?"true":"false");
    if (claims[0]==claims[1] || !claims[0] || !claims[1]) return EXIT_FAILURE;
    if (sem_init(&buses,0,2)) { perror("sem_init"); return EXIT_FAILURE; }
    for(int i=0;i<8;i++) check(pthread_create(&threads[i],NULL,transport,NULL),"create");
    for(int i=0;i<8;i++) check(pthread_join(threads[i],NULL),"join");
    printf("bus_peak=%d capacity=2\n",peak);
    if (peak>2) return EXIT_FAILURE;
    sem_destroy(&buses);
    task tasks[4]={{"Flight",100,10,0,0},{"Passenger",500,2,0,0},
                   {"AI-observer",200,5,0,0},{"Decision-observer",100,10,0,0}};
    for(int i=0;i<4;i++) check(pthread_create(&threads[i],NULL,periodic,&tasks[i]),"create");
    for(int i=0;i<4;i++) {
        check(pthread_join(threads[i],NULL),"join");
        printf("task=%s period_ms=%d max_response_ms=%.6f misses=%d\n",tasks[i].name,tasks[i].period_ms,tasks[i].maximum,tasks[i].misses);
    }
    puts("POSIX validation OK; ordinary OS scheduling, no hard real-time guarantee.");
    pthread_cond_destroy(&condition); pthread_mutex_destroy(&mutex);
    return EXIT_SUCCESS;
}
