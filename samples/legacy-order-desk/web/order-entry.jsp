<%@ taglib uri="/tags/struts-html" prefix="html" %>
<html:form action="/order/create">
  Customer: <html:text property="customerId"/>
  SKU: <html:text property="sku"/>
  Quantity: <html:text property="qty"/>
  <html:submit value="Place order"/>
</html:form>
<html:link action="/order/cancel" paramId="orderNo" paramName="order" paramProperty="orderNo">Cancel</html:link>
