delete from pay;
delete from ord;
delete from item;
delete from cust;
delete from sqlite_sequence where name = 'pay';
update sqlite_sequence set seq = 4999 where name = 'ord';
