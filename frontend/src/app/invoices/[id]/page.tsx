import { InvoicePage } from "@/components/invoice-page";

export default async function Page(props: PageProps<"/invoices/[id]">) {
  const { id } = await props.params;
  return <InvoicePage id={id} />;
}
