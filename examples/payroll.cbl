      *> SPDX-License-Identifier: MIT
      *> A week's pay, with overtime after 40 hours.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. PAYROLL.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
           COPY PAYREC.
       01  WS-OUT              PIC Z(4)9.99.
       01  WS-OLD-RATE         PIC 9(3)V99.
       PROCEDURE DIVISION.
       MAIN-LOGIC.
           MOVE 45 TO PAY-HOURS.
           MOVE 20.50 TO PAY-RATE.
           PERFORM COMPUTE-PAY THRU COMPUTE-PAY-EXIT.
           MOVE PAY-GROSS TO WS-OUT.
           DISPLAY "GROSS " WS-OUT.
           STOP RUN.
       COMPUTE-PAY.
           MOVE "N" TO PAY-FLAG.
           COMPUTE PAY-GROSS = PAY-HOURS * PAY-RATE.
           IF PAY-HOURS NOT > 40
              GO TO COMPUTE-PAY-EXIT
           END-IF.
           SET PAY-OVERTIME TO TRUE.
           COMPUTE PAY-GROSS = PAY-GROSS
                   + (PAY-HOURS - 40) * PAY-RATE / 2.
       COMPUTE-PAY-EXIT.
           EXIT.
       REPORT-YEAR.
           DISPLAY "NOTHING PERFORMS THIS".
