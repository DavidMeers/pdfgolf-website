<?php
// Names copied from photos of the clubhouse board sheets (5 Dec 2026), to give the tee time test
// something realistic to look at. Only names that could be read with confidence are included.
// Served as api/booking-demo-seed.php; it outputs nothing if opened in a browser.
if (basename($_SERVER['SCRIPT_FILENAME'] ?? '') === basename(__FILE__)) { exit; }

return [
    '2026-12-13' => [
        '10:00' => ['G Harries', 'R Entwistle', 'Patrik Leje'],
        '10:50' => ['Ron van Dijk', 'Cora van Dijk'],
        '11:00' => ['Sam Tobin', 'Paul Tobin', 'Macca'],
        '11:10' => ['J Wilson', 'Rod Smith', 'B Newnham', 'B Beck'],
        '11:20' => ['P Anthony', 'L Anthony', 'S Thomas', 'M Thomas'],
        '11:30' => ['Scott Miren', 'Duane Wessels', 'Bob Hart'],
        '11:50' => ['Peter Noone', 'Duncan Leopold', 'Cotty', 'Dave Clutterbuck'],
        '12:00' => ['M Abbott', 'D Meers', 'A Ratcliffe', 'G Fox'],
        '12:10' => ['Dave Chicken', 'Alan Geary', 'Paul Whitfield', 'Ian Barnes'],
    ],
    '2026-12-16' => [
        '10:00' => ['G Harries', 'R Entwistle', 'M Evans'],
        '10:50' => ['Ron van Dijk', 'Cora van Dijk', 'Chris Suckling'],
        '11:00' => ['Peter Noone', 'Paddy Noone', 'Sam Tobin', 'Macca'],
        '11:10' => ['Cotty', 'Russ W', 'Dave Clutterbuck', 'Jean Wilson'],
        '11:20' => ['B Newnham', 'B Beck', 'P Anthony', 'L Anthony'],
        '11:30' => ['Ian Galloway', 'Janice Galloway', 'Rod Smith', 'Reb Smith'],
        '11:50' => ['Ann de Jongh', 'Tess Noone', 'Duane Wessels', 'Scott Miren'],
        '12:00' => ['M Abbott', 'G Fox', 'A Ratcliffe', 'D Leopold'],
    ],
    '2026-12-20' => [
        '10:00' => ['G Harries', 'R Entwistle', 'M Gower', 'E Petersson'],
        '11:00' => ['Macca', 'Foxy', 'Scott', 'Duane'],
        '11:10' => ['Rod Smith', 'Reb Smith', 'B Newnham', 'B Beck'],
        '11:20' => ['Peter Noone', 'Patrik Leje', 'Anita Gjaevran', 'Sim Richards'],
        '11:30' => ['P Anthony', 'L Anthony', 'M Evans', 'C Newland'],
        '11:40' => ['Sam Tobin', 'Paul Tobin', 'Duncan Leopold', 'Paul Mott'],
        '11:50' => ['Ann de Jongh', 'Tess Noone', 'Ian Galloway', 'Janice Galloway'],
        '12:00' => ['D Leckie', 'A Ratcliffe', 'M Abbott', 'D Meers'],
    ],
];
