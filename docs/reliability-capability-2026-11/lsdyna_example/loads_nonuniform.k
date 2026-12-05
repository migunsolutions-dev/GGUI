*KEYWORD
$ GGUI one-way export. Pressure is gauge Pa. Positive pressure acts along the
$ segment normal, and the node order follows the fluid-to-structure normal.
$ Units: time s, pressure Pa, length m. This file was not executed in LS-DYNA.
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp     lcint
         1         0         1         1         0         0         0         0
$#                a1                  o1
                   0                1000
               0.001                1000
*LOAD_SEGMENT
$#    lcid        sf        at        n1        n2        n3        n4
         1         1         0        11        12        13        14
$ face east
*DEFINE_CURVE
$#    lcid      sidr       sfa       sfo      offa      offo    dattyp     lcint
         2         0         1         1         0         0         0         0
$#                a1                  o1
                   0                4000
               0.001                4000
*LOAD_SEGMENT
$#    lcid        sf        at        n1        n2        n3        n4
         2         1         0        21        22        23        24
$ face north
*END
