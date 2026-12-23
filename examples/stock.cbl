      *> SPDX-License-Identifier: MIT
      *> Totals a week of stock. Its loop runs one day too many, on
      *> purpose: run_cobol says where it dies, and reduce_cobol makes
      *> it small.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. STOCK.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-WEEK.
           05  WS-DAY          PIC 9(3) OCCURS 7 TIMES.
       01  WS-I                PIC 99.
       01  WS-TOTAL            PIC 9(5) VALUE 0.
       01  WS-NAME             PIC X(10) VALUE "WAREHOUSE".
       01  WS-COUNTED-ON       PIC 9(8).
       01  WS-LINE             PIC X(40).
       PROCEDURE DIVISION.
       MAIN-LOGIC.
           PERFORM FILL-WEEK.
           PERFORM ADD-DAY VARYING WS-I FROM 1 BY 1
                   UNTIL WS-I > 8.
           PERFORM SHOW-TOTAL.
           STOP RUN.
       FILL-WEEK.
           PERFORM VARYING WS-I FROM 1 BY 1 UNTIL WS-I > 7
              COMPUTE WS-DAY(WS-I) = WS-I * 10
           END-PERFORM.
           DISPLAY "COUNTING " WS-NAME.
       ADD-DAY.
           ADD WS-DAY(WS-I) TO WS-TOTAL.
       SHOW-TOTAL.
           STRING WS-NAME DELIMITED BY SPACE
                  " HOLDS " DELIMITED BY SIZE
                  WS-TOTAL DELIMITED BY SIZE
                  INTO WS-LINE.
           DISPLAY WS-LINE.
