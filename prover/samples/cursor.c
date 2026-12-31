#include <stdlib.h>
#include "notes.h"
struct n { struct n *next OWNED OPT; int k; }; struct l { int *v OWNED OPT COUNT(n); int n; };
int ok1(struct n *l) { struct n *b = l; while (b->next) b = b->next; struct n *x OWNED = TAKE(b->next); if (x) { b->next = TAKE(x->next); free(x); } return b->k; }
int ok2(struct n *l) { struct n *b = l; if (b->next) free(TAKE(b->next->next)); return b->k; }
int b1(struct n *l) { struct n *b = l; struct n *c = b->next; if (!c) return 0; free(TAKE(b->next)); return c->k; }
int b2(struct n *l) { struct n *b = l; struct n *c = l; while (c->next) c = c->next; free(TAKE(b->next)); return c->k; }
int b3(struct n *l) { struct n *b = l, *c = l; while (c->next) c = c->next; struct n *x OWNED = TAKE(b->next); int k = c->k; free(x); return k; }
int b4(struct n *l) { struct n *b = l, *c = b; while (b->next) b = b->next; free(TAKE(c->next)); return b->k; }
int b5(struct n *l) { struct n *b = l; if (!b->next) return 0; int *k = &b->next->k; free(TAKE(b->next)); return *k; }
int b6(struct n *l) { struct n *b = l; if (b->next && b->next->next) { struct n *c = b->next; free(TAKE(b->next)); return c->next->k; } return 0; }
int b7(struct l *l) { int *b = l->v; free(TAKE(l->v)); return b ? *b : 0; }
int b8(struct l *l COUNT(2)) { struct l *b = l; int *c = b[1].v; free(TAKE(b[1].v)); return c ? *c : 0; }
int main(void) { struct n a = {0}; struct l l[2] = {0}; return ok1(&a) + ok2(&a) + b1(&a) + b2(&a) + b3(&a) + b4(&a) + b5(&a) + b6(&a) + b7(l) + b8(l); }
