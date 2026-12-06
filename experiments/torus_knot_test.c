/*
 * torus_knot_test.c — Torus knot (p,q) prototype on 144x144 field
 * Maps knot step t -> (x,y) = ((p*t)%144, (q*t)%144).
 * Tests closure, distinctness, field-index bijection for candidate (p,q).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define N 144
#define FIELD (N*N)

static int gcd(int a,int b){ while(b){int t=a%b;a=b;b=t;} return a<0?-a:a; }

static int test_knot(int p,int q){
    /* require coprime to N for simple closed curve of length N */
    int coprime = (gcd(p,N)==1 && gcd(q,N)==1);
    char *seen = calloc(FIELD,1);
    int x=0,y=0;
    int distinct=0;
    int collision=0;
    for (int t=0;t<N;t++){
        x=(p*t)%N; if(x<0)x+=N;
        y=(q*t)%N; if(y<0)y+=N;
        int idx=y*N+x;
        if (seen[idx]){ collision=1; }
        else { seen[idx]=1; distinct++; }
    }
    int xn=(p*N)%N, yn=(q*N)%N;
    int closed = (xn==0 && yn==0);
    printf("  (p=%d,q=%d) coprime=%d gcd(p,q,N)=(%d,%d,%d): distinct=%d/%d collision=%s closed=%s\n",
           p,q,coprime, gcd(p,N), gcd(q,N), gcd(gcd(p,N),gcd(q,N)), distinct, N,
           collision?"YES":"NO", closed?"YES":"NO");
    free(seen);
    return (distinct==N && closed);
}

int main(void){
    printf("Torus knot test on %dx%d field (N=%d)\n", N,N,N);
    printf("Candidate pairs (coprime to %d):\n", N);
    int pairs[][2] = {{1,1},{1,5},{5,1},{5,7},{7,5},{7,11},{11,7},{13,17},{17,13},{1,7},{7,1}};
    int np = sizeof(pairs)/sizeof(pairs[0]);
    int pass=0;
    for (int i=0;i<np;i++){
        if (test_knot(pairs[i][0],pairs[i][1])) pass++;
    }
    /* also test non-coprime to show failure mode */
    printf("Non-coprime (expected fail/partial):\n");
    int bad[][2] = {{2,3},{3,3},{6,9},{12,18}};
    for (int i=0;i<4;i++) test_knot(bad[i][0],bad[i][1]);
    printf("PASS: %d/%d coprime knots closed+distinct\n", pass, np);
    return 0;
}
