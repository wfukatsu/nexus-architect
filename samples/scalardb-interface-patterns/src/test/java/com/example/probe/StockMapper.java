package com.example.probe;

import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

/** MyBatis mapper over inventory_svc.stock. */
@Mapper
interface StockMapper {

  @Insert("INSERT INTO stock (item_id, quantity) VALUES (#{itemId}, #{quantity})")
  int insert(@Param("itemId") String itemId, @Param("quantity") int quantity);

  @Update("UPDATE stock SET quantity = quantity + #{delta} WHERE item_id = #{itemId}")
  int addQuantity(@Param("itemId") String itemId, @Param("delta") int delta);

  @Select("SELECT quantity FROM stock WHERE item_id = #{itemId}")
  Integer quantityOf(@Param("itemId") String itemId);
}
