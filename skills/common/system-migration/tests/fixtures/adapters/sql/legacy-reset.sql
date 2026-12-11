delete from fax_log;
delete from orders;
delete from items;
delete from customers;
update sqlite_sequence set seq = 999 where name = 'orders';
