*KEYWORD
$ GGUI one-way export. Pressure is gauge Pa. Positive pressure acts along the
$ segment normal, and the node order follows the fluid-to-structure normal.
$ Units: time s, pressure Pa, length m. This file was not executed in LS-DYNA.
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp     lcint
         1         0         1         1         0         0         0         0
$#                a1                  o1
                   0                2500
               0.001                2500
*LOAD_SEGMENT
$#    lcid        sf        at        n1        n2        n3        n4
         1         1         0         1         2         3         4
$ face uniform
*END
