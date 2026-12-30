/*
 * sample2.c - a slightly bigger example (statistics pipeline, depth 4).
 *
 *   main -> read_data, process, report
 *   process -> normalise, sort_data, stats
 *   stats -> mean, variance        variance -> mean
 *   sort_data -> compare (called from the insertion sort)
 *   report -> median, percentile   (percentile is only called when n > 50)
 *
 * Input file: first number = N, then N numbers.
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

static double *data; static int n;

double mean(const double *a, int len)
{
    double s = 0; for (int i = 0; i < len; i++) s += a[i];
    return len ? s / len : 0;
}
double variance(const double *a, int len)
{
    double m = mean(a, len), s = 0;
    for (int i = 0; i < len; i++) s += (a[i] - m) * (a[i] - m);
    return len ? s / len : 0;
}
int compare(double a, double b) { return a < b ? -1 : (a > b); }

void sort_data(double *a, int len)
{
    for (int i = 1; i < len; i++) {
        double k = a[i]; int j = i - 1;
        while (j >= 0 && compare(a[j], k) > 0) { a[j + 1] = a[j]; j--; }
        a[j + 1] = k;
    }
}
void normalise(double *a, int len)
{
    double m = mean(a, len), sd = sqrt(variance(a, len));
    if (sd == 0) return;
    for (int i = 0; i < len; i++) a[i] = (a[i] - m) / sd;
}
double median(const double *a, int len) { return len ? a[len / 2] : 0; }
double percentile(const double *a, int len, int p) { return len ? a[(len - 1) * p / 100] : 0; }

void stats(double *a, int len, double *m, double *v) { *m = mean(a, len); *v = variance(a, len); }

void read_data(FILE *in)
{
    if (fscanf(in, "%d", &n) != 1) n = 0;
    data = malloc(sizeof(double) * (n ? n : 1));
    for (int i = 0; i < n; i++) if (fscanf(in, "%lf", &data[i]) != 1) data[i] = 0;
}
void process(void)
{
    double m, v;
    normalise(data, n);
    sort_data(data, n);
    stats(data, n, &m, &v);
    printf("mean=%.4f var=%.4f\n", m, v);
}
void report(void)
{
    printf("median=%.4f\n", median(data, n));
    if (n > 50) printf("p90=%.4f\n", percentile(data, n, 90));
}
int main(int argc, char **argv)
{
    FILE *in = argc > 1 ? fopen(argv[1], "r") : stdin;
    if (!in) { perror("open"); return 1; }
    read_data(in); process(); report();
    free(data);
    return 0;
}
