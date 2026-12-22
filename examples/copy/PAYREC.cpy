      *> SPDX-License-Identifier: MIT
       01  PAY-REC.
           05  PAY-HOURS       PIC 9(3)V9 COMP-3.
           05  PAY-RATE        PIC 9(3)V99.
           05  PAY-GROSS       PIC 9(5)V99.
           05  PAY-FLAG        PIC X.
               88  PAY-OVERTIME VALUE "Y".
