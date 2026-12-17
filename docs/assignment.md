# Semester project assignment (English translation of the original Moodle text)

> Translation of the course assignment (the Czech original is in the git history). Do not edit –
> changes and interpretation belong in `requirements.md`.
> Last updated on Moodle: Sunday 18 January 2026, 21:54.

## Common requirements

- Programs must support both interactive and batch control (e.g. adding and removing a process).
- It is advisable to implement some basic CLI (not mandatory if the API can be used).
- A REST API must be implemented through which the whole node can be controlled (join, leave, kill, ... operations).
- Besides the correctness of the algorithm, also focus on presenting the results.
  - The goal is to make it clear what your program is doing at any moment.
  - Log clear output to the console and to file(s).
  - Log lines will carry a logical-time timestamp.
- Each node will have a unique identifier.
  - A combination of IP address and port is recommended.
- It is recommended to implement the ability to delay sending/receiving a message.
  - Useful for producing concurrent situations.

## Possible assignments

### Chat program
A program that sends messages between nodes. Messages must always be totally orderable across the whole system (for synchronisation use either a 'leader' or system-wide mutual exclusion). Nodes will implement at least these functions: send/receive a message, log out of the system, quit without logging out, log into the system.

### Shared variable
Implement a program for accessing a shared variable. Implement the access either with a 'leader' or with system-wide mutual exclusion. Nodes will implement at least these functions: read/write the variable, log out of the system, quit without logging out, log into the system.

### Shared memory
Implement a program providing shared memory. Use one of the algorithms for distributed memory. Nodes will implement at least these functions: read/write the memory content at address X, log out of the system, quit without logging out, log into the system.

### Deadlock detection
Implement a program that handles deadlock (of resources, by an a priori/a posteriori method; in communication).

### Distributed computation
Implement a program that detects termination of a distributed computation. The computation can be started on any node; nodes will be able to pass work on and also to ask for work.

After consulting your lab instructor you may propose your own assignment.

## Assignment specification

The algorithm will be assigned to you by lot. You will find out which one in a table on MS Teams, where you then need to specify the remaining parameters.

The specification must have a unique combination of 4 parameters:
- the type of problem the project solves (leader election, termination detection, …) – assigned (related to the algorithm)
- the implemented symmetric algorithm (Chang-Roberts, Ricart-Agrawala, …) – assigned
- the programming language and the message transport (Java RMI, C++ CORBA, Java JMS, Python sockets, …)
- the functionality of the project (chat, shared variable, …)

This quadruple will be unique for each student. Reservations are made in the table on MS Teams (any collisions are resolved by lot when the lecturers/instructors check the document).

A late specification is penalised by 10 % of the points (+ another 10 % for each started calendar week, i.e. a three-week delay can mean a 40 % penalty).

## Submission and presentation

A working project must be submitted and presented before the exam (at the latest by the end of the exam period). See the course main page for dates.

The submitted materials will include:
- Source code with the required libraries and a guide/script for getting it running.
- A short report (1–3 A4 pages) describing the basic operation (what nodes remember, how they connect, how topology recovery works, when and how the implemented algorithm runs, ...) + responding to the relevant recommendations for your assignment type (see the FAQ page). The report is meant to make presenting and checking the project easier and faster.
- Everything packed in an archive (zip) named `<username>_<specification>.<archive_extension>` (e.g. `macejp1_LE_Ch.Ro_Java.RMI_chat.zip`).

Submission procedure:
- An assignment "Semester project – submission" has been created on Moodle. Please upload your project archive there.
- If your project is in a version control system (strongly recommended, e.g. gitlab.fel.cvut.cz), please mention it in a note.
- The submission time is determined by the Moodle submission.

Late submission penalties:
| Delay | Penalty |
|---|---|
| 0 – 10 min | −5 % |
| 10 min – 7 days | −10 % |
| 7 – 12 days | −60 % |
| 12 – 18 days | −80 % |
| 18 days or more | −100 % |

## Minimum presentation configuration

- 5 nodes/processes on 5 physical machines (or VMs); with a shared user disk, in different directories.
- with limited resources – 5 nodes/processes and 3 physical machines (VMs – e.g. host system + 2 VMs)

## Questions / Answers / Recommendations

See Semester project – FAQ (`faq.md`).
