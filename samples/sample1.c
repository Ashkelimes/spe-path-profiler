/*
 * sample1.c - the running example of the assignment.
 *
 * Reproduces the call structure analysed in the course spreadsheet sheet3.xlsx:
 *
 *   main -> square | cube | f1 | f2
 *   f1   -> square, cube          (and clamp, only when the input is > LIMIT)
 *   f2   -> cube,   square        (square only for even inputs)
 *
 * Input file (one request per line):   <op> <value>
 *   S v -> main calls square(v)         C v -> main calls cube(v)
 *   F v -> main calls f1(v)             G v -> main calls f2(v)
 * Generate inputs with scripts/gen_input.py.
 */
#include <stdio.h>
#include <stdlib.h>

#define LIMIT 1000

long square(long x) { return x * x; }
long cube(long x)   { return x * x * x; }
long clamp(long x)  { return x > LIMIT ? LIMIT : x; }

long f1(long v)
{
    long r = square(v) + cube(v);
    if (v > LIMIT)               /* never true for the default input -> a path with frequency 0 */
        r = clamp(r);
    return r;
}

long f2(long v)
{
    long r = cube(v);
    if (v % 2 == 0)              /* only even values reach square() */
        r += square(v);
    return r;
}

int main(int argc, char **argv)
{
    FILE *in = argc > 1 ? fopen(argv[1], "r") : stdin;
    char op;
    long v, total = 0;

    if (!in) { perror("open input"); return 1; }
    while (fscanf(in, " %c %ld", &op, &v) == 2) {
        switch (op) {
        case 'S': total += square(v); break;
        case 'C': total += cube(v);   break;
        case 'F': total += f1(v);     break;
        case 'G': total += f2(v);     break;
        default:  fprintf(stderr, "unknown op %c\n", op);
        }
    }
    printf("checksum=%ld\n", total);
    return 0;
}
