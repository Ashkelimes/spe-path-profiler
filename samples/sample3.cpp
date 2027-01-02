// sample3.cpp - tiny C++ program (bonus: free functions + member functions; OO is out of scope
// of the assignment, this only shows that the compiler-hook tool also copes with C++ names).
#include <cstdio>
#include <cstdlib>

namespace util { long twice(long x) { return 2 * x; } }

class Account {
    long bal;
public:
    Account() : bal(0) {}
    void deposit(long v) { bal += util::twice(v); }
    long balance() const { return bal; }
};

long process(Account &a, int n)
{
    for (int i = 1; i <= n; i++) a.deposit(i);
    return a.balance();
}

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 10;
    Account acc;
    std::printf("balance=%ld\n", process(acc, n));
    return 0;
}
